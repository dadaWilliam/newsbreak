from __future__ import annotations
from typing import Annotated, Literal, Optional, Union
from pydantic import BaseModel, Field


# ── Event classification ──────────────────────────────────────────────────────

EventType = Literal[
    "sports", "tech_product", "cultural", "politics",
    "disaster", "science", "business", "other"
]

UrgencyLevel = Literal["breaking", "developing", "scheduled", "concluded"]


class ColorTheme(BaseModel):
    primary_hex: str        # e.g. "#E8073F"
    accent_hex: str         # e.g. "#003DA5"
    text_on_primary: str    # "white" or "black"
    theme_rationale: str    # why these colors were chosen


class ClassificationResult(BaseModel):
    event_type: EventType
    urgency: UrgencyLevel
    key_entities: list[str]         # top 3-5 entity names to anchor searches
    search_queries: list[str]       # 5 targeted Tavily queries
    sections_to_render: list[str]   # ordered list of section type names
    color_theme: ColorTheme


# ── Section types (discriminated union) ──────────────────────────────────────

class ScheduleItem(BaseModel):
    date: str
    time: Optional[str] = None
    title: str
    description: Optional[str] = None
    venue: Optional[str] = None
    status: Literal["upcoming", "live", "completed", "cancelled"] = "upcoming"


class ScheduleSection(BaseModel):
    type: Literal["schedule"] = "schedule"
    title: str
    items: list[ScheduleItem]


class ParticipantItem(BaseModel):
    name: str
    role: str                       # "Defending Champion", "Host Country", "Candidate", etc.
    country: Optional[str] = None
    country_code: Optional[str] = None  # ISO 3166-1 alpha-2, e.g. "BR", "DE", "FR"
    description: str
    status: Optional[str] = None    # "eliminated", "qualified", "competing", etc.
    image_url: Optional[str] = None # photo/logo from search results


class ParticipantsSection(BaseModel):
    type: Literal["participants"] = "participants"
    title: str
    participant_label: str          # singular: "Team", "Artist", "Candidate"
    items: list[ParticipantItem]


class ComparisonRow(BaseModel):
    aspect: str
    baseline_value: str
    new_value: str
    verdict: Literal["better", "worse", "similar", "different"]


class ComparisonSection(BaseModel):
    type: Literal["comparison"] = "comparison"
    title: str
    baseline_label: str
    new_label: str
    rows: list[ComparisonRow]


class StatItem(BaseModel):
    label: str
    value: str
    unit: Optional[str] = None
    context: Optional[str] = None   # one-line interpretation


class StatisticsSection(BaseModel):
    type: Literal["statistics"] = "statistics"
    title: str
    stats: list[StatItem]


class BriefingSection(BaseModel):
    type: Literal["briefing"] = "briefing"
    title: str
    paragraphs: list[str]           # 2-4 narrative paragraphs


class ResourceItem(BaseModel):
    label: str
    url: str
    description: str
    category: Optional[str] = None  # "Watch Live", "Official Site", "Emergency", etc.


class ResourcesSection(BaseModel):
    type: Literal["resources"] = "resources"
    title: str
    items: list[ResourceItem]


class LocationItem(BaseModel):
    name: str
    country: str
    region: Optional[str] = None
    role: str                       # "Host City", "Affected Area", "Venue"
    description: str


class GeographySection(BaseModel):
    type: Literal["geography"] = "geography"
    title: str
    locations: list[LocationItem]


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


# ── Universal page fields ─────────────────────────────────────────────────────

class KeyFact(BaseModel):
    label: str
    value: str
    icon: str           # single emoji


class Entity(BaseModel):
    name: str
    role: str
    type: Literal["person", "org", "place"]
    notable_for: str                    # one sentence
    website_domain: Optional[str] = None  # e.g. "openai.com" — used to fetch logo


class TimelineItem(BaseModel):
    date: str
    title: str
    description: str
    significance: Literal["low", "medium", "high"]


class Source(BaseModel):
    title: str
    url: str
    domain: str
    published_at: Optional[str] = None


class TopicPageData(BaseModel):
    # Always present
    title: str
    subtitle: str
    event_type: EventType
    urgency: UrgencyLevel
    generated_at: str               # ISO timestamp
    summary: str                    # 2-3 sentence hook
    key_facts: list[KeyFact]        # 4-6 at-a-glance facts
    entities: list[Entity]          # 3-8 key people/orgs/places
    timeline: list[TimelineItem]    # 4-8 chronological events
    sections: list[PageSection]     # ordered, type-specific sections
    sources: list[Source]
    color_theme: ColorTheme
    hero_image_url: Optional[str] = None   # best image from search results

    # Metadata (not rendered on page)
    raw_input: str
    search_queries_used: list[str]
