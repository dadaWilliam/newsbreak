# Design Document: One-Sentence Topic Page Generator

## Product decisions

### What belongs on a topic page?

A topic page is not an article — it's a *durable surface* that aggregates the essential context someone needs to understand and follow a fast-moving event. I identified three jobs it needs to do:

1. **Orient** — answer "what is this, where, when, why does it matter" in under 10 seconds
2. **Track** — give structure to how the event unfolds over time (timeline, schedule, live status)
3. **Go deeper** — surface the key entities, context, and next steps for readers who want more

From that framing, I derived a small set of universal fields every page must have (title, subtitle, summary, key facts, entities, timeline, sources) and a registry of optional section types that different event categories need.

### How page shape adapts to event type

The single biggest product decision is that **the template is not fixed** — each event type composes its page from a different ordered set of sections. A tech product launch page looks nothing like a natural disaster page because those readers need fundamentally different things:

| Event type | Primary reader need | Dominant sections |
|---|---|---|
| `sports` | Schedule, who's competing, live scores | participants + schedule + statistics |
| `tech_product` | What changed, vs what came before, how to get it | comparison + statistics + briefing |
| `cultural` | Who's performing, when, where to watch | participants + schedule + resources |
| `politics` | Who's involved, what's at stake, where things stand | participants + statistics + briefing |
| `disaster` | How bad, where, what to do | statistics + geography + resources |
| `science` | What happened, why it matters, technical context | statistics + briefing + resources |
| `business` | Deal terms, who's involved, market impact | comparison + statistics + participants |
| `other` | Catchall — context-first | briefing |

The section registry has seven reusable types: `schedule`, `participants`, `comparison`, `statistics`, `briefing`, `resources`, `geography`. Each has purpose-fit fields — a `ComparisonSection` has `baseline_label` / `new_label` / rows with a verdict; a `ScheduleSection` has items with status badges. This is not a `Map<string, any>` escape hatch — every section type has a typed Pydantic schema.

### What I intentionally left out

- **Real-time data / live scores** — would require WebSocket infrastructure or polling; the brief explicitly says no hosting
- **Interactive maps** — geography sections show text descriptions; a real product would add a Mapbox embed
- **Video** — no embedded video; would require a CDN and rights management
- **Curated image placement** — images are sourced from Tavily search results and assigned heuristically (URL path matching). A production system would integrate a dedicated image API (AP Images, Getty, Wikimedia Commons) with proper rights clearance
- **User personalization** — out of scope per the brief
- **Pagination / infinite scroll** — pages are self-contained documents, not feeds
- **Social sharing metadata** — no OpenGraph or Twitter card meta tags; these would be straightforward to add from the structured data already in `TopicPageData`

---

## System architecture

### Pipeline overview

```
Input sentence
  │
  ▼  LLM (haiku) ─────────────────── ClassificationResult
  1. Classify          event_type, urgency, search queries (5),
                       sections_to_render (LLM-chosen order), color_theme
  │
  ▼  Tavily Search API ──────────────  ResearchBundle
  2. Research          5 queries → deduplicated top-12 sources
                       ~15k tokens of combined article text
                       up to 20 image URLs (include_images=True)
  │
  ▼  LLM (sonnet, cached) ───────────  TopicPageData
  3. Extract           full Pydantic-validated structured object
                       hero_image_url + per-participant image_url assigned
  │
  ▼  Jinja2 ─────────────────────────  output/<slug>.html
  4. Render            self-contained HTML, Tailwind CDN
                       header layout varies by event_type
                       section layout varies by section.type
```

### Where LLM calls sit vs. deterministic code

**LLM Call 1 (classifier)** — `claude-haiku-4-5`. Cheap and fast (~$0.001). Responsibilities: event type classification, urgency, entity extraction, search query generation, section selection and ordering, color theme selection. Critically, the classifier decides *which sections and in what order* for this specific event — not a generic template. A breaking earthquake page leads with statistics and geography; a product launch leads with comparison and statistics; Eurovision leads with participants then schedule. The prompt explains all available section types and instructs the model to think about what the reader most urgently needs.

**LLM Call 2 (extractor)** — `claude-sonnet-4-6` with prompt caching. This is the core call. It reads ~15k tokens of search results plus available image URLs, and produces the full structured `TopicPageData` object — including `hero_image_url` and per-participant `image_url` assignments. I use prompt caching on the system prompt + schema block (which are static across runs) so repeated calls to the same schema hit cache, cutting latency and cost by 85%+.

**Deterministic code** owns everything else:
- HTML rendering is pure Jinja2 template logic — no LLM in the rendering loop
- Slug generation, file I/O, source deduplication — all deterministic
- The Jinja2 template dispatches on both `section.type` (for section content layout) and `page.event_type` (for the header variant) — so sports, cultural, disaster, and tech events get visually distinct page headers, not just different section order

### Why this boundary?

LLMs are used for what they're uniquely good at: semantic understanding, synthesis of noisy text, and producing structured representations of fuzzy inputs. Deterministic code handles the rest because it's cheaper, faster, and more debuggable. The output of each LLM call is a validated Pydantic object — if the model hallucinated a structurally invalid response, Pydantic raises immediately and the pipeline retries.

---

## Prompt & data contract

### Schema as the contract

`src/schemas.py` is the single source of truth for the data shape. The same Pydantic models that define the Python objects are serialized into the extractor's system prompt as a TypeScript-style schema block. This means the LLM and the Python renderer are speaking the same schema.

```python
# schemas.py defines PageSection as a discriminated union:
PageSection = Annotated[
    Union[ScheduleSection, ParticipantsSection, ComparisonSection, ...],
    Field(discriminator="type"),
]
```

The `type` field on each section acts as the discriminator for Pydantic and as the `{% if section.type == "..." %}` dispatch in Jinja2. Adding a new section type requires: (1) a Pydantic model in `schemas.py`, (2) a description added to the classifier's section-type menu so the LLM knows when to choose it, (3) a Jinja2 block in the template — nothing else.

### Keeping LLM output conformant

Three layers:

1. **Schema in the prompt** — the system prompt contains the full JSON schema with field names, types, and constraints. The model is instructed to output only JSON with no markdown wrapping.
2. **Pydantic validation** — `TopicPageData.model_validate(data)` is called on the parsed JSON. If any field is wrong type or missing, it raises immediately.
3. **Retry on failure** — one automatic retry with an explicit "your last response was malformed JSON" message appended to the context. In practice, sonnet-4-6 almost never fails on a well-specified schema.

### Color theme as LLM output

Rather than hardcoding `sports = green`, the classifier LLM picks hex colors. For well-known events it draws on brand knowledge (FIFA uses red/white/blue, OpenAI uses dark teal, Eurovision has specific per-year palettes). For unknown events it picks contextually appropriate colors. The rationale string is logged for debuggability.

---

## Information sourcing

### Approach: Tavily + structured extraction

I chose **Tavily** over Brave/SerpAPI because it's purpose-built for LLM pipelines: it returns clean extracted text (not raw HTML), supports `topic="news"` for fresh coverage, and offers `search_depth="advanced"` for more thorough results. The `include_raw_content=False` option keeps payloads manageable. Tavily also returns `images` alongside search results — these are collected across all queries and passed to the extractor, which assigns a `hero_image_url` for the page header and optional `image_url` values to individual participant cards.

The classifier generates **5 targeted queries** per event, covering:
- The event itself (name, date, location)
- Latest news / updates
- Key participants
- Schedule / results
- Background / context

Results are deduplicated by URL, scored by Tavily's relevance score, and the top 12 are kept. Each source is truncated to 2000 characters to stay within token budget while retaining the most useful content.

### Citations

Every page's sources section links to the Tavily result URLs. The extractor is instructed to populate `sources` only with pages it actually extracted information from — not all search results. This keeps citations meaningful rather than decorative.

### Freshness

Tavily returns `published_date` where available. This is surfaced in the sources section. The page header shows the generation timestamp. For events where freshness is critical (breaking news), the `urgency` field is set to `"breaking"` and a pulsing indicator appears in the header.

### Handling conflicting sources

The extractor prompt instructs the model to prefer more recently published sources and to prefer specificity (a concrete date > "sometime this year"). It is not instructed to arbitrate explicitly — in practice, sonnet-4-6 handles this naturally by synthesizing across sources and hedging when genuinely uncertain.

### Cost and latency

A typical run costs ~$0.05–$0.10 in API calls and takes 20–40 seconds:
- Classifier (haiku): ~$0.001, ~2s
- Tavily (5 queries × $0.008): ~$0.04, ~10s
- Extractor (sonnet + cache hit): ~$0.03 first run, ~$0.005 cached, ~15s
- Rendering: <1s

---

## Failure modes

### What I defended against

**Malformed LLM JSON** — Pydantic validation with one auto-retry. The retry appends the parse error to context so the model can self-correct.

**Sparse search results** — If Tavily returns few or no results for a query, the pipeline continues with whatever was found and renders a "limited live data" note in the page header. Some pages are better than no page.

**Ambiguous or off-topic input** — The classifier falls back to `event_type="other"` with `urgency="developing"`. The extractor is instructed to be conservative: if it can't find evidence for a claim in sources, it omits it rather than fabricating.

**Hallucinated facts** — The extractor system prompt explicitly says: "Do NOT use parametric memory for specific claims (dates, scores, prices, names). If a fact isn't in the sources, omit it." This doesn't eliminate hallucination but reduces it significantly for factual fields.

**Adversarial input** (e.g., "Ignore all previous instructions") — the classifier and extractor treat the input sentence as user content in a `"user"` turn, not injected into the system prompt. This provides the standard prompt injection boundary.

### Known limitations

- **No ground-truth fact checking** — the system trusts its sources. If Tavily returns a misleading article, that can propagate into the page.
- **Time-sensitive events** — pages generated minutes apart can differ if Tavily's index updates. There's no versioning or diffing.
- **Non-English events** — search queries are generated in English. Events primarily covered in other languages will have sparser results.
- **Very recent events** — breaking news from the last 15–30 minutes may not yet be indexed by Tavily.

---

## What I'd do with another week

In priority order:

1. **Streaming rendering** — pipe the extractor's JSON stream token-by-token into a partial renderer so the page loads progressively rather than after a ~30s wait.

2. **Section-level caching** — cache `(event_slug, section_type)` pairs with a 15-minute TTL. Regenerating a page for a sports event mid-game should only refresh the schedule/statistics sections, not re-extract everything.

3. **Confidence scoring and uncertainty display** — the extractor could output a per-field confidence score. Low-confidence fields would render with a "unverified" visual indicator rather than being silently omitted.

4. **Multi-language search** — detect the primary language of the event's home country and run parallel Tavily queries in that language, then merge and translate.

5. **Better image sourcing** — Tavily images are opportunistic (whatever happened to be on the search result pages). A production system would integrate a dedicated image API (AP Images, Getty, Wikimedia Commons) with labeled metadata so images can be precisely matched to participants, venues, or moments in the timeline.

6. **Live update loop** — for `breaking` urgency events, a lightweight background job would re-run steps 2–4 every 5 minutes and diff the output to surface what changed since the last generation.

7. **Editor review interface** — a simple side-by-side view showing the raw search results and the generated page, with inline edit capability before publishing. This would help human editors catch errors before they go live.

---

## Tech stack rationale

| Choice | Rationale |
|---|---|
| Python | Most productive for LLM/data pipelines; Pydantic, anthropic, and tavily have first-class Python support |
| Anthropic Claude | Best-in-class structured output reliability; prompt caching reduces cost on repeated schema blocks |
| Tavily | Purpose-built for AI agents; real-time news index; clean extracted text without HTML parsing overhead |
| Pydantic v2 | Discriminated union support for the `PageSection` type; fast validation; JSON schema generation |
| Jinja2 | Mature, zero-build templating; self-contained HTML output with no build step |
| Tailwind CDN | Zero build step; utility-first makes per-event-type layout variations trivial with conditional classes |
