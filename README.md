# One-Sentence Topic Page Generator

Give it one sentence describing a real, current event — it researches the web and produces a self-contained, polished HTML topic page in about 30 seconds.

**Input:**
```
"The 2026 FIFA World Cup kicks off at Estadio Azteca on June 11, 2026."
```

**Output:** A full-page HTML document with a hero image, sticky key-facts strip, team participant cards with country flags, match schedule, host-city geography, timeline, and cited sources — styled with the FIFA brand color palette the classifier picked from its knowledge of the logo.

Three pre-built examples are in `output/`. Open any file directly in a browser — no server, no build step.

---

## Quick start

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Add API keys
cp .env.example .env
# Edit .env: set ANTHROPIC_API_KEY and TAVILY_API_KEY

# 4. Generate a page
python generate.py "Your one-sentence event description."
# Output: output/<slug>.html — open in any browser
```

---

## API keys

| Variable | Provider | Free tier |
|---|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) | Yes |
| `TAVILY_API_KEY` | [app.tavily.com](https://app.tavily.com) | 1 000 searches/month |

Both keys go in `.env` (gitignored). See `.env.example` for the variable names.

---

## Pre-built examples

| Page | Event type | Sections rendered |
|---|---|---|
| `output/2026-fifa-world-cup.html` | `sports` | participants · schedule · briefing · geography · resources |
| `output/eurovision-song-contest-2026.html` | `cultural` | participants · schedule · briefing · resources |
| `output/gpt-55-instant-becomes-chatgpts-default-model.html` | `tech_product` | comparison · statistics · briefing · resources |

---

## What every page contains

**Universal (always rendered)**

- Event-type-specific **header** with hero image, urgency indicator, and brand color palette
- Sticky **key facts strip** — 4–6 at-a-glance facts that follow as you scroll
- **Overview** paragraph and scrollable **Key Players** panel (org logos via Clearbit, country flags for national teams)
- **Timeline** — chronological events, color-coded by significance
- **Sources** — links to the pages the extractor actually drew facts from

**Conditional sections** (chosen and ordered by the classifier LLM per event)

| Section type | Used for |
|---|---|
| `participants` | Teams, artists, candidates — with images and status |
| `schedule` | Match fixtures, show dates, key deadlines |
| `comparison` | Before/after or A-vs-B table (product launches, elections) |
| `statistics` | Key numbers with context |
| `briefing` | Narrative background paragraphs |
| `geography` | Host cities, affected areas, venues |
| `resources` | Where to watch, official sites, emergency contacts |

---

## How it works

```
Input sentence
    │
    ▼  claude-haiku-4-5  (~2 s, ~$0.001)
1. Classify
   → event_type · urgency · key entities · 5 search queries
     sections_to_render (LLM-chosen order) · brand color theme
    │
    ▼  Tavily search API  (~10 s, ~$0.04)
2. Research
   → 5 targeted queries → deduplicated top-12 sources
     ~15 k tokens of article text + up to 20 image URLs
    │
    ▼  claude-sonnet-4-6 + prompt caching  (~15 s, ~$0.03 first / ~$0.005 cached)
3. Extract
   → Pydantic-validated TopicPageData
     hero_image_url + per-participant image_url assigned from search images
    │
    ▼  Jinja2 + Tailwind CSS CDN  (<1 s)
4. Render
   → output/<slug>.html  (self-contained, no assets, no server)
```

Total: ~30 seconds · ~$0.07 per page. See `DESIGN.md` for architecture and design rationale.

---

## Project structure

```
generate.py            CLI entry point
src/
  schemas.py           Pydantic models — single source of truth for the data contract
  classifier.py        LLM Call 1: classification, query generation, color theme
  researcher.py        Tavily search + deduplication + image collection
  extractor.py         LLM Call 2: structured extraction with prompt caching
  pipeline.py          Orchestration + per-step timing logs
  renderer.py          Jinja2 → HTML
templates/
  topic_page.html      One master template; dispatches on section.type and event_type
output/                Pre-built HTML examples (committed; open directly)
.env.example           API key variable names (no values)
DESIGN.md              Full architecture and design rationale
```
