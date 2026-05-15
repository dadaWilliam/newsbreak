"""
Step 2: Execute Tavily searches and bundle results for the extractor.
"""

import os
from dataclasses import dataclass, field
from tavily import TavilyClient


@dataclass
class SearchResult:
    title: str
    url: str
    domain: str
    content: str        # truncated to ~2000 chars
    published_date: str | None
    score: float


@dataclass
class ResearchBundle:
    results: list[SearchResult]
    combined_text: str          # single concatenated string for the LLM
    queries_used: list[str]
    image_urls: list[str] = field(default_factory=list)  # images from all search pages


def _extract_domain(url: str) -> str:
    try:
        from urllib.parse import urlparse
        return urlparse(url).netloc.replace("www.", "")
    except Exception:
        return url


def research(queries: list[str]) -> ResearchBundle:
    client = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])

    seen_urls: set[str] = set()
    seen_images: set[str] = set()
    all_results: list[SearchResult] = []
    all_images: list[str] = []

    for query in queries:
        try:
            resp = client.search(
                query=query,
                search_depth="advanced",
                topic="news",
                max_results=5,
                include_raw_content=False,
                include_images=True,
            )
            for r in resp.get("results", []):
                url = r.get("url", "")
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                content = r.get("content", "")[:2000]
                all_results.append(SearchResult(
                    title=r.get("title", ""),
                    url=url,
                    domain=_extract_domain(url),
                    content=content,
                    published_date=r.get("published_date"),
                    score=r.get("score", 0.0),
                ))

            # Collect images returned by Tavily for this query
            for img_url in resp.get("images", []):
                if img_url and img_url not in seen_images:
                    seen_images.add(img_url)
                    all_images.append(img_url)

        except Exception as e:
            print(f"  [researcher] query failed: {query!r} — {e}")

    # Sort by score desc, keep top 12
    all_results.sort(key=lambda r: r.score, reverse=True)
    all_results = all_results[:12]

    # Keep top 20 images (passed to extractor for hero + participant assignment)
    all_images = all_images[:20]

    # Build combined text for extractor
    parts = []
    for i, r in enumerate(all_results, 1):
        date_str = f" ({r.published_date})" if r.published_date else ""
        parts.append(
            f"[SOURCE {i}] {r.title}{date_str}\nURL: {r.url}\n{r.content}"
        )
    combined_text = "\n\n---\n\n".join(parts)

    return ResearchBundle(
        results=all_results,
        combined_text=combined_text,
        queries_used=queries,
        image_urls=all_images,
    )
