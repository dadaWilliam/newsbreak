"""
LLM Call 1: classify the event and generate search queries.
Uses claude-haiku-4-5 — fast and cheap for this structured classification task.
"""

import json
import os
from anthropic import Anthropic
from .schemas import ClassificationResult

SYSTEM_PROMPT = """\
You are an event intelligence classifier. Given a one-sentence event description, output a JSON object for routing a topic-page generation pipeline.

Output ONLY valid JSON — no markdown, no explanation.

## Available section types (choose the most relevant for this specific event)
- "participants"  — competing teams, performing artists, election candidates, crew members
- "schedule"      — match fixtures, show set-times, key dates, launch windows
- "comparison"    — new vs old product/model, before vs after, deal terms vs market
- "statistics"    — key numbers (casualties, ratings, market cap, team records, attendance)
- "briefing"      — background context and why-it-matters narrative
- "resources"     — where to watch, official sites, emergency contacts, how-to-help
- "geography"     — host cities, affected regions, venue locations

## Your job: pick the RIGHT sections for THIS specific event — not a generic template
Ask yourself: if a reader lands on this page, what do they most urgently want to know?
Order sections so the most critical information appears first.

## Output schema
{
  "event_type": "sports" | "tech_product" | "cultural" | "politics" | "disaster" | "science" | "business" | "other",
  "urgency": "breaking" | "developing" | "scheduled" | "concluded",
  "key_entities": [string, ...],        // 3-5 key proper nouns
  "search_queries": [string, ...],      // exactly 5 targeted queries for fresh news
  "sections_to_render": [string, ...],  // ordered subset of available section types
  "color_theme": {
    "primary_hex": string,              // real brand/event hex color if known
    "accent_hex": string,
    "text_on_primary": "white" | "black",
    "theme_rationale": string           // one sentence explaining the choice
  }
}

For color_theme: use real brand colors where you know them (FIFA 2026 uses red/white/blue, Eurovision Vienna 2026 has its own palette, OpenAI/ChatGPT uses dark teal/green). Otherwise pick contextually fitting colors.

For search_queries: vary coverage — the event itself, latest updates, key participants, schedule/results, and background.

## Examples

Input: "Eurovision 2026 is being held in Vienna from May 12 to May 16."
Reasoning: readers most want the lineup, then the show schedule, then where to watch — that order.
Output: {"event_type":"cultural","urgency":"developing","key_entities":["Eurovision 2026","Vienna","EBU"],"search_queries":["Eurovision 2026 Vienna grand final results winner","Eurovision 2026 competing countries artists songs","Eurovision 2026 semifinal 1 2 results qualified","Eurovision Song Contest 2026 Vienna schedule show times","Eurovision 2026 where to watch broadcast stream"],"sections_to_render":["participants","schedule","resources","briefing"],"color_theme":{"primary_hex":"#00A8E0","accent_hex":"#FF6B00","text_on_primary":"white","theme_rationale":"Eurovision 2026 Vienna uses cyan-blue and orange from the official event brand"}}

Input: "A 7.8 magnitude earthquake struck Istanbul at 3am local time."
Reasoning: readers need damage stats immediately, then where it hit, then how to help — briefing comes last.
Output: {"event_type":"disaster","urgency":"breaking","key_entities":["Istanbul","Turkey","earthquake"],"search_queries":["Istanbul earthquake 7.8 magnitude casualties damage 2026","Istanbul earthquake rescue operations response","Turkey earthquake affected districts buildings collapsed","Istanbul earthquake international aid response","Turkey earthquake preparedness seismic risk"],"sections_to_render":["statistics","geography","resources","briefing"],"color_theme":{"primary_hex":"#DC2626","accent_hex":"#F59E0B","text_on_primary":"white","theme_rationale":"Red and amber signal urgency and danger appropriate for a breaking disaster"}}
"""


def classify(event_sentence: str) -> ClassificationResult:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": event_sentence}],
    )

    raw = response.content[0].text.strip()

    # Haiku sometimes wraps output in ```json ... ``` despite instructions
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0].strip()

    if not raw:
        raise ValueError(f"Classifier returned empty response. Full response: {response}")

    data = json.loads(raw)
    return ClassificationResult.model_validate(data)
