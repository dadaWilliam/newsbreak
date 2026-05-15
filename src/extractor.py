"""
LLM Call 2: extract structured TopicPageData from research bundle.
Uses claude-sonnet-4-6 with prompt caching on the system prompt + schema block.
"""

import json
import os
from datetime import datetime, timezone

import anthropic

from .schemas import ClassificationResult, TopicPageData
from .researcher import ResearchBundle

SCHEMA_BLOCK = """\
## Output Schema

Produce a JSON object matching this TypeScript-style schema exactly.
All fields are required unless marked `| null`.

```
{
  "title": string,
  "subtitle": string,
  "event_type": string,
  "urgency": string,
  "generated_at": string,       // ISO 8601 UTC timestamp
  "summary": string,            // 2-3 sentence hook
  "hero_image_url": string | null,   // best image URL from the provided image list, or null
  "key_facts": [                // exactly 4-6 items
    { "label": string, "value": string, "icon": string }
  ],
  "entities": [                 // 3-8 items
    { "name": string, "role": string, "type": "person"|"org"|"place", "notable_for": string,
      "website_domain": string | null  // e.g. "openai.com", "google.com" — for logo fetching. null for persons/places }
  ],
  "timeline": [                 // 4-8 items, chronological
    { "date": string, "title": string, "description": string, "significance": "low"|"medium"|"high" }
  ],
  "sections": [ ... ],          // see SECTIONS below
  "sources": [
    { "title": string, "url": string, "domain": string, "published_at": string | null }
  ],
  "color_theme": {
    "primary_hex": string, "accent_hex": string,
    "text_on_primary": "white"|"black", "theme_rationale": string
  },
  "raw_input": string,
  "search_queries_used": [string]
}
```

## SECTIONS

Only populate sections listed in `sections_to_render`. Each section has a `"type"` discriminator.

### "schedule"
```
{ "type": "schedule", "title": string, "items": [
  { "date": string, "time": string|null, "title": string, "description": string|null,
    "venue": string|null, "status": "upcoming"|"live"|"completed"|"cancelled" }
]}
```

### "participants"
```
{ "type": "participants", "title": string, "participant_label": string, "items": [
  { "name": string, "role": string, "country": string|null,
    "country_code": string|null,  // ISO 3166-1 alpha-2 code, e.g. "BR", "DE", "FR". Include for national teams/countries. null for individuals/orgs.
    "description": string, "status": string|null, "image_url": string|null }
  // For image_url: pick a URL from the provided image list if one plausibly matches
  // this participant (e.g. the URL path contains their name/country). Otherwise null.
]}
```

### "comparison"
```
{ "type": "comparison", "title": string, "baseline_label": string, "new_label": string, "rows": [
  { "aspect": string, "baseline_value": string, "new_value": string,
    "verdict": "better"|"worse"|"similar"|"different" }
]}
```

### "statistics"
```
{ "type": "statistics", "title": string, "stats": [
  { "label": string, "value": string, "unit": string|null, "context": string|null }
]}
```

### "briefing"
```
{ "type": "briefing", "title": string, "paragraphs": [string, ...] }
```

### "resources"
```
{ "type": "resources", "title": string, "items": [
  { "label": string, "url": string, "description": string, "category": string|null }
]}
```

### "geography"
```
{ "type": "geography", "title": string, "locations": [
  { "name": string, "country": string, "region": string|null, "role": string, "description": string }
]}
```
"""

SYSTEM_PROMPT_STATIC = """\
You are a structured data extraction engine for a news topic page generator.

Given a one-sentence event description, a classification result, web search results, and a list of image URLs, produce a single JSON object representing a complete topic page.

## Critical rules
1. ONLY use facts that appear in the provided search results. Do NOT invent specific claims (dates, scores, prices, names). If a fact isn't in the sources, omit it or set to null.
2. Output ONLY valid JSON — no markdown fences, no preamble, no explanation.
3. Populate ONLY the section types listed in `sections_to_render`, in that order.
4. For `sources`: include only pages you actually drew information from.
5. Fewer accurate items beats many guessed items.

## Image assignment rules
- `hero_image_url`: Pick the single most representative image from the provided list. Prefer wide/landscape event photos over logos or portraits. If none are suitable, set null.
- Participant `image_url`: Only assign an image if the URL path clearly relates to that participant (name or country code in the path). Do not guess — set null if uncertain.
- Never fabricate image URLs. Only use URLs from the provided list.
"""


def extract(
    event_sentence: str,
    classification: ClassificationResult,
    bundle: ResearchBundle,
    current_time: datetime | None = None,
) -> TopicPageData:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    if current_time is None:
        current_time = datetime.now(timezone.utc)

    images_block = ""
    if bundle.image_urls:
        images_block = "\n## Available image URLs\n" + "\n".join(
            f"- {url}" for url in bundle.image_urls
        )

    user_content = f"""\
## Event description
{event_sentence}

## Classification
- event_type: {classification.event_type}
- urgency: {classification.urgency}
- key_entities: {', '.join(classification.key_entities)}
- sections_to_render (in this order): {', '.join(classification.sections_to_render)}
- suggested color theme: primary={classification.color_theme.primary_hex}, accent={classification.color_theme.accent_hex}
- search_queries_used: {json.dumps(bundle.queries_used)}
- current UTC time: {current_time.isoformat()}
{images_block}

## Web search results
{bundle.combined_text}

## Your task
Extract and structure the above into the JSON schema.
Render these sections in order: {', '.join(classification.sections_to_render)}.
"""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT_STATIC,
                "cache_control": {"type": "ephemeral"},
            },
            {
                "type": "text",
                "text": SCHEMA_BLOCK,
                "cache_control": {"type": "ephemeral"},
            },
        ],
        messages=[{"role": "user", "content": user_content}],
    )

    raw = response.content[0].text.strip()

    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0]

    data = json.loads(raw)

    data["raw_input"] = event_sentence
    data["search_queries_used"] = bundle.queries_used
    data["generated_at"] = current_time.isoformat()

    return TopicPageData.model_validate(data)
