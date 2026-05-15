"""
Orchestrates the 4-step pipeline: classify → research → extract → render.
"""

import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .classifier import classify
from .researcher import research
from .extractor import extract
from .renderer import render


def _slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-+", "-", text)
    return text.strip("-")[:60]


def run(event_sentence: str, output_dir: Path | None = None) -> Path:
    if output_dir is None:
        output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)

    print(f"\n[1/4] Classifying event…")
    t0 = time.time()
    classification = classify(event_sentence)
    print(f"      type={classification.event_type}, urgency={classification.urgency}")
    print(f"      sections={classification.sections_to_render}")
    print(f"      ({time.time()-t0:.1f}s)")

    print(f"\n[2/4] Researching ({len(classification.search_queries)} queries)…")
    t0 = time.time()
    bundle = research(classification.search_queries)
    print(f"      {len(bundle.results)} sources collected ({time.time()-t0:.1f}s)")

    if not bundle.results:
        print("      WARNING: no search results — page will have limited content", file=sys.stderr)

    print(f"\n[3/4] Extracting structured data…")
    t0 = time.time()
    page_data = extract(event_sentence, classification, bundle, now)
    print(f"      title: {page_data.title!r} ({time.time()-t0:.1f}s)")

    print(f"\n[4/4] Rendering HTML…")
    t0 = time.time()
    html = render(page_data)
    slug = _slugify(page_data.title)
    out_path = output_dir / f"{slug}.html"
    out_path.write_text(html, encoding="utf-8")
    print(f"      saved → {out_path} ({time.time()-t0:.1f}s)")

    return out_path
