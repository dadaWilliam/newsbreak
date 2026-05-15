# Design Document: One-Sentence Topic Page Generator

---

## Product decisions

### What belongs on a topic page?

A topic page is not an article — it's a *durable surface* that aggregates the essential context someone needs to understand and follow a fast-moving event. I framed three jobs it needs to do:

1. **Orient** — answer "what is this, where, when, why does it matter" in under 10 seconds
2. **Track** — give structure to how the event unfolds over time (timeline, schedule, live status)
3. **Go deeper** — surface the key entities, context, and next steps for readers who want more

From that framing I derived two layers of output:

- **Universal fields** every page must have regardless of event type: title, subtitle, urgency, summary, key facts, entities, timeline, sources. These are always rendered and always in the same position.
- **A registry of optional section types** that compose differently by event category. These are not all rendered — the classifier picks which ones and in what order for this specific event.

### Section selection is LLM-driven, not hardcoded

The most important product decision in the architecture is that **the section list is not a lookup table**. I deliberately rejected a hardcoded matrix like `sports → [participants, schedule, statistics]`. A hardcoded matrix fails the moment the event is unusual: a sports event with a major venue controversy needs a geography section first, not a participant grid. A product launch where the API pricing change is the news needs a comparison section up front, not a feature overview.

Instead, the classifier LLM is given the full section-type menu (seven types, with descriptions of when each is useful) and asked to reason about what the reader most urgently needs for this specific event, in order. The few-shot examples in the prompt anchor it: for an earthquake, statistics and geography come before briefing; for Eurovision, participants and schedule come before context. The table below shows typical outcomes — but these emerge from LLM reasoning, not a switch statement:

| Event type | Primary reader need | Typical sections |
|---|---|---|
| `sports` | Who's competing, when, where | participants · schedule · statistics · geography |
| `tech_product` | What changed vs. before, how to get it | comparison · statistics · briefing · resources |
| `cultural` | Who's performing, when, where to watch | participants · schedule · briefing · resources |
| `politics` | Who's involved, what's at stake | participants · statistics · briefing · resources |
| `disaster` | How bad, where, what to do | statistics · geography · briefing · resources |
| `science` | What happened, why it matters | statistics · briefing · resources |
| `business` | Deal terms, market impact | comparison · statistics · participants · briefing |
| `other` | Context first | briefing |

### Color theme as event-specific brand knowledge

Rather than hardcoding `sports = green`, the classifier picks a hex color palette for each specific event. FIFA 2026 gets red and gold from the actual FIFA brand; an OpenAI product launch gets the ChatGPT dark teal; Eurovision Vienna gets its specific edition palette. The classifier outputs a `ColorTheme` with `primary_hex`, `accent_hex`, `text_on_primary` (for contrast), and a `theme_rationale` string (logged for debuggability). These become CSS custom properties `--primary` and `--accent` that propagate through the entire template without any hard-coded color logic.

### Image strategy: three complementary sources

Images come from three different sources serving different roles:

1. **Tavily search images** — collected across all 5 research queries, passed as a list to the extractor, which assigns a `hero_image_url` for the page header and per-participant `image_url` values where the URL path clearly matches the participant. The extractor is explicitly instructed never to fabricate image URLs — only use URLs from the provided list.

2. **Clearbit logo API** (`logo.clearbit.com/{domain}`) — used for org entities in the Key Players panel. The `website_domain` field on `Entity` (e.g. `"fifa.com"`, `"openai.com"`) drives this. Falls back to Google's favicon API on `onerror`, then to an initial-letter avatar if both fail.

3. **Flag CDN** (`flagcdn.com/w640/{country_code}.png`) — used for national team participant cards in sports events. The `country_code` field (ISO 3166-1 alpha-2) on `ParticipantItem` drives this. Falls back to the primary/accent gradient on `onerror`.

The guiding principle across all three: **never generate image URLs; only use URLs from trusted, deterministic sources or from actual search results**. This avoids 404s from hallucinated paths.

### What I intentionally left out

- **Real-time data / live scores** — requires WebSocket infrastructure; the brief says no hosting
- **Interactive maps** — geography sections show text descriptions; a real product would add a Mapbox embed
- **Social sharing metadata** — no OpenGraph or Twitter Card tags; straightforward to add from the existing structured data, but not useful for local file delivery
- **Curated editorial images** — Tavily images are opportunistic (whatever was on the search result pages). A production system would integrate AP Images or Getty with proper rights clearance and labeled metadata
- **User personalization** — out of scope per the brief
- **Pagination** — pages are self-contained documents, not feeds

---

## System architecture

### Pipeline overview

```
Input sentence
  │
  ▼  LLM (claude-haiku-4-5) ─────────────────  ClassificationResult
  1. Classify
     event_type · urgency · key_entities (3–5)
     search_queries (5) · sections_to_render (ordered)
     color_theme {primary_hex, accent_hex, text_on_primary}
  │
  ▼  Tavily Search API ──────────────────────  ResearchBundle
  2. Research
     5 queries → up to 50 raw results
     → deduplicated by URL, sorted by relevance score
     → top 12 kept, each truncated to 2 000 chars
     → up to 20 image_urls collected across all queries
  │
  ▼  LLM (claude-sonnet-4-6 + caching) ─────  TopicPageData
  3. Extract
     full Pydantic-validated structured object
     hero_image_url assigned from image list
     participant image_url assigned where URL path matches
  │
  ▼  Jinja2 + Tailwind CDN ──────────────────  output/<slug>.html
  4. Render
     header variant chosen by event_type
     section layout chosen by section.type
     self-contained HTML, no assets, no server
```

### LLM call 1 — Classifier (haiku)

**Model choice:** `claude-haiku-4-5`. Fast (~2 s), cheap, and well-suited to classification tasks. The output is a `ClassificationResult` — not free text.

**Responsibilities:** Event type, urgency, entity extraction, search query generation, section selection and ordering, color theme. Critically: **the classifier decides which sections appear and in what order** for this specific event, not a generic template for the event type.

**Why classify before searching?** The search queries and section choices are downstream of classification. Generating 5 targeted queries (e.g., for FIFA: "2026 FIFA World Cup schedule Group A", "Estadio Azteca opening match June 11", …) produces far better research than generic queries. The section selection informs the extractor on what to focus on.

### LLM call 2 — Extractor (sonnet + caching)

**Model choice:** `claude-sonnet-4-6`. The core call — reads ~15 k tokens of search results and produces the full structured page object. Needs more capability than haiku for synthesis, schema compliance, and image URL matching.

**Prompt caching:** The system prompt and schema block are static across all runs. 

**Why not tool use / function calling?** Structured JSON output via a prompted schema is more reliable than tool-use for this payload size. Tool use adds a round-trip for each field group; a single-shot JSON response with a well-specified schema in the prompt + Pydantic validation produces valid output in one call for `claude-sonnet-4-6`.

### Deterministic code owns everything else

HTML rendering is pure Jinja2 — no LLM in the rendering loop. The template dispatches on **two independent axes**:
- `section.type` — determines the content layout within each card (a `participants` section renders a card grid; a `comparison` section renders a table)
- `page.event_type` — determines the header visual variant (sports gets a dark gradient hero; cultural gets a full-bleed image with overlay; tech gets a clean gradient from primary to accent)

These two axes are orthogonal: a `sports` event with a `briefing` section uses the sports header and the briefing section layout — they don't interfere.

---

## Prompt & data contract

### Schema as the contract

`src/schemas.py` is the single source of truth. The same Pydantic models that define the Python runtime objects are serialized as a TypeScript-style schema block into the extractor's system prompt. The LLM and the Python renderer are speaking the same schema.

The key structural decision is the **discriminated union** for sections:

```python
PageSection = Annotated[
    Union[
        ScheduleSection,
        ParticipantsSection,
        ComparisonSection,
        StatisticsSection,
        BriefingSection,
        ResourcesSection,
        GeographySection,
    ],
    Field(discriminator="type"),
]
```

The `"type"` field on each section serves as the discriminator for Pydantic (runtime validation) and as the dispatch key in the Jinja2 template (`{% if section.type == "schedule" %}`). Adding a new section type is three steps: add a Pydantic model, add a description to the classifier prompt, add a Jinja2 block. Nothing else changes.

### Keeping LLM output conformant — three layers

**Layer 1 — Schema in the prompt.** The extractor system prompt contains the full schema with field names, types, nullability, and constraints (e.g., "exactly 4–6 items" for `key_facts`, "4–8 items" for `timeline`). The model is instructed to output only valid JSON — no markdown fences, no preamble. A fence-stripping guard in the extractor handles the rare case where the model wraps output anyway.

**Layer 2 — Pydantic validation.** `TopicPageData.model_validate(data)` is called on the parsed JSON immediately after the LLM call. Missing required fields, wrong types, or invalid discriminator values raise a `ValidationError` immediately. The pipeline catches this and retries.

**Layer 3 — Retry with error context.** On a validation failure, the pipeline retries once with the original message plus an appended system note: `"Your previous response failed validation: {error}. Output only valid JSON matching the schema."` In practice, `claude-sonnet-4-6` almost never fails on a well-specified schema; the retry has only been triggered by transient issues.

### Field-level constraints in the prompt

Beyond types, the schema block specifies behavioral constraints:

- `hero_image_url` and participant `image_url`: "Only use URLs from the provided image list. Never fabricate a URL. Set null if uncertain."
- `sources`: "Include only pages you actually drew facts from."
- `key_facts`: "Exactly 4–6 items."
- `country_code`: "ISO 3166-1 alpha-2. Include for national teams. Null for individuals and organizations."

These constraints reduce hallucination in specific high-risk fields without requiring post-hoc fact checking.

---

## Information sourcing

### Tavily for web research

I chose Tavily over Brave/SerpAPI for three reasons: it returns clean extracted text rather than raw HTML (no scraping layer needed), it supports `topic="news"` which prioritizes recent coverage, and `search_depth="advanced"` retrieves more content per result. The `include_raw_content=False` option keeps payloads manageable.

### Five targeted queries per event

The classifier generates 5 queries per event covering:
1. The event itself (name, date, location)
2. Latest news and updates
3. Key participants or teams
4. Schedule, results, or details
5. Background and context

For the FIFA World Cup, this generates queries like "2026 FIFA World Cup opening match Mexico South Africa June 11" rather than just "FIFA World Cup 2026" — surface-level queries return surface-level results.

### Deduplication and truncation

Results from all 5 queries are merged, deduplicated by URL, and sorted by Tavily's relevance score. The top 12 are kept. Each source's text is truncated to 2 000 characters. This truncation is intentional: the first 2 000 characters of a news article contain most of the key facts (lede, key figures, dates, locations); the rest is often filler and quotes. Keeping 12 × 2 000 chars fits comfortably within the extractor's context window while leaving headroom for the schema and instruction tokens.

### Image collection pipeline

Every Tavily result includes image URLs for images on that page. These are collected across all 5 queries (deduped) and passed to the extractor as an `## Available image URLs` block. The extractor is then responsible for:

- **`hero_image_url`**: pick the single most representative, landscape-format image for the page header. Prefer event photos over logos or portrait shots.
- **Participant `image_url`**: only assign if the URL path clearly contains the participant's name or country code. The instruction is explicit: "Do not guess — set null if uncertain."

This means images are never fabricated and are always drawn from real search results for the event being researched. The onerror handlers in the template ensure a graceful fallback (gradient bar) if an image URL is invalid by the time the page is opened.

### Citations

The `sources` array in the page is populated only with pages the extractor explicitly says it used — not all 12 search results. The extractor is instructed to treat sources as citations: "Include only pages you actually drew information from." Each source link in the rendered page goes to the real URL, with the domain and publication date shown.

### Freshness

Tavily's `published_date` is surfaced in the sources section. The page header shows the generation timestamp. Events with `urgency="breaking"` show a pulsing indicator. There is no automatic re-generation — a new `python generate.py` call produces a fresh page from fresh search results.

### Cost and latency

| Step | Time | Cost (typical) |
|---|---|---|
| Classify (haiku) | ~2 s | ~$0.001 |
| Research (5 Tavily queries) | ~10 s | ~$0.040 |
| Extract (sonnet, first run) | ~15 s | ~$0.030 |
| Extract (sonnet, cache hit) | ~12 s | ~$0.005 |
| Render (Jinja2) | <1 s | — |
| **Total** | **~30 s** | **~$0.07 first / ~$0.05 cached** |

---

## Failure modes

### What I defended against

**Malformed LLM JSON** — Pydantic validation on every LLM response, with one auto-retry that appends the validation error to context. The fence-stripping guard in the extractor handles the most common failure (wrapping output in markdown code blocks despite instructions).

**Sparse or no search results** — The pipeline continues with whatever Tavily returned. If results are very thin, the extractor produces a page with less content and lower-confidence facts. A `limited_data` flag could be added to `TopicPageData` to render a "limited live data" banner; this is a known gap.

**Ambiguous or off-topic input** — The classifier falls back to `event_type="other"` with a `briefing`-only section list. The extractor is instructed to be conservative: "If a fact isn't in the sources, omit it or set it to null rather than fabricating."

**Hallucinated facts** — The extractor system prompt says explicitly: "ONLY use facts that appear in the provided search results. Do NOT invent specific claims (dates, scores, prices, names)." This reduces but does not eliminate hallucination. The `sources` section at the bottom of every page links to the ground-truth articles so readers can verify.

**Hallucinated image URLs** — Image URLs are never fabricated by the LLM. The extractor is only given URLs from real Tavily results and is instructed to use only those URLs or set null. Logo URLs (Clearbit) and flag URLs (flagcdn.com) are constructed deterministically from domain names and ISO country codes — no LLM involvement. `onerror` handlers in the template provide fallbacks at every image point.

**Prompt injection** — The input sentence is placed in the `user` turn, not interpolated into the system prompt. The classifier and extractor treat it as content to analyze, not instructions to follow.

**Adversarial or nonsense input** — The classifier routes these to `other` type with `urgency="developing"`. The extractor finds little in search results and produces a sparse briefing page. The page renders gracefully; there is no hard failure.

### Known limitations

- **No ground-truth fact checking** — the system trusts Tavily's sources. A misleading article can propagate into the page.
- **Very recent events** — breaking news from the last 15–30 minutes may not be indexed by Tavily.
- **Non-English events** — queries are generated in English. Events primarily covered in other languages produce sparser results.
- **Time-sensitive pages** — pages generated minutes apart can differ as Tavily's index updates. There is no versioning or change tracking.
- **Image rights** — Tavily images are used as-is from search results. A production system needs rights clearance.

---

## Visual and UX decisions

### Information hierarchy

The sticky key-facts strip (4–6 facts, always visible at the top) is the fastest orientation mechanism — it answers "what, when, where" before the reader reads a word of prose. The summary paragraph directly below provides context. The sections below that provide depth. This is a deliberate three-speed structure: scan → read → explore.

### Event-type-specific headers

Every event type gets a visually distinct header, not just different section content. Sports events get a full-bleed dark gradient hero image (venues look best against dark), suggesting live broadcast energy. Cultural events get a full-opacity hero image with a bottom-up gradient overlay, similar to a concert poster. Tech events get a clean gradient from primary to accent with the image at 12% opacity — minimal, suggesting precision. Disaster/politics events get a high-contrast layout prioritizing the urgency indicator. These variants are Jinja2 conditionals on `page.event_type` — not CSS classes.

### Entity panel design

The Key Players panel is deliberately scrollable with a max-height cap (340px). For events with many entities (8 is the schema max, but could be reduced), this prevents the panel from dominating the layout. A "scroll ↓" hint appears when there are more than 4 entities. Org entities get their real logo via the Clearbit logo API; person entities get an initial-letter avatar; place entities get an accent-colored initial avatar.

### Participant card images

Participant cards use three fallback tiers in order: (1) a photo URL from search results if the URL path clearly matches the participant, (2) a country flag from flagcdn.com scaled to correct aspect ratio (`height:100%; width:auto`) if a country code is known, (3) a slim gradient bar if neither is available. The aspect-ratio-correct flag rendering (preserving the natural flag dimensions at fixed height, centered) was a deliberate choice over forcing a 16:9 crop.

---

## What I'd do with another week

In priority order — each item is concrete, not hand-wavy:

**1. Confidence indicators on uncertain fields** — The extractor could output a `confidence: "high" | "medium" | "low"` field alongside key facts and timeline items. Low-confidence items would render with a visual marker ("unverified") rather than appearing with the same visual weight as well-sourced facts. This is a meaningful editorial honesty signal.

**2. Multi-language research** — Detect the primary language of the event's home country (already inferable from `key_entities` in the classification) and run parallel Tavily queries in that language. For Eurovision Vienna, German-language Austrian news sources would produce much richer local context than English queries alone.

**3. Better image sourcing** — Tavily images are opportunistic — whatever happened to appear on the search result pages. A dedicated integration with Wikimedia Commons (free, rights-cleared, labeled) or AP Images (licensed) would enable precise participant photo matching by name, not URL-path heuristics.

**4. Editor review interface** — A lightweight side-by-side view showing the raw search results alongside the generated page, with inline edit capability before "publishing" (saving the HTML). This would let editors catch sourcing errors before they go live without requiring them to read JSON.

**5. Live update loop** — For `breaking` urgency events, a background job would re-run steps 2–4 every 5 minutes and diff the output to surface what changed (new timeline items, updated schedule status, changed statistics). This turns the static page into a live document.

---

## Tech stack rationale

| Choice | Rationale |
|---|---|
| Python 3.11 | Most productive for LLM/data pipelines; Pydantic, anthropic, and tavily SDKs have first-class Python support |
| `claude-haiku-4-5` (classify) | Fast and cheap for structured classification tasks; ~$0.001/call vs ~$0.03 for sonnet |
| `claude-sonnet-4-6` (extract) | Best-in-class structured output reliability for a ~15 k token input; prompt caching reduces cost on the static schema block by ~85% |
| Tavily | Purpose-built for LLM agents; returns clean extracted text without HTML parsing; `topic="news"` prioritizes fresh coverage; `include_images=True` provides image URLs without a separate search |
| Pydantic v2 | Discriminated union support for the `PageSection` type without boilerplate; fast `model_validate`; error messages that are useful in retry prompts |
| Jinja2 | Mature, zero-build templating; self-contained HTML output with no compilation step |
| Tailwind CSS (CDN) | Zero build step; utility-first makes per-event-type layout variants trivial with conditional class strings; no custom CSS framework to maintain |
