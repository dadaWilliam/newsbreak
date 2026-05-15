# One-Sentence Topic Page Generator

Takes a one-sentence event description and generates a polished, self-contained HTML topic page backed by live web research.

## Quick start

```bash
# 1. Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set up API keys
cp .env.example .env
# Edit .env and fill in ANTHROPIC_API_KEY and TAVILY_API_KEY

# 4. Generate a topic page
python generate.py "Eurovision 2026 is being held in Vienna from May 12 to May 16."
```

The output HTML file is written to `output/` and can be opened directly in any browser — no server needed.

## API keys required

| Key | Where to get it |
|---|---|
| `ANTHROPIC_API_KEY` | https://console.anthropic.com |
| `TAVILY_API_KEY` | https://app.tavily.com |

Both have free tiers sufficient for generating several pages.

## Example inputs

```bash
python generate.py "OpenAI rolled out GPT-5.5 Instant as the default model in ChatGPT in May 2026."

python generate.py "Eurovision 2026 is being held in Vienna from May 12 to May 16."

python generate.py "The 2026 FIFA World Cup kicks off at Estadio Azteca on June 11, 2026."
```

Pre-built output for all three is in `output/`.

## How it works

```
Input sentence
    │
    ▼  [claude-haiku-4-5]
1. Classify   →  event_type, urgency, search queries, color theme
    │
    ▼  [Tavily search API]
2. Research   →  up to 12 deduplicated web sources (real-time)
    │
    ▼  [claude-sonnet-4-6 + prompt caching]
3. Extract    →  structured TopicPageData (Pydantic-validated JSON)
    │
    ▼  [Jinja2 + Tailwind CSS]
4. Render     →  self-contained HTML file
```

See `DESIGN.md` for a full architecture and design rationale.

## Project structure

```
generate.py          CLI entry point
src/
  schemas.py         Pydantic data models (single source of truth)
  classifier.py      LLM Call 1 — event classification + search queries
  researcher.py      Tavily search + source deduplication
  extractor.py       LLM Call 2 — structured extraction (with caching)
  pipeline.py        Orchestrates all four steps
  renderer.py        Jinja2 → HTML
templates/
  topic_page.html    Responsive template (all section types)
output/              Generated HTML files (committed as examples)
```
