"""Structured output contract for the AI Writing Assistant.

Validated server-side. `faq` is returned in the contract now (embedded in
description markdown for visitors) and reserved for a dedicated DB/JSON-LD
field in phase 2 — do not wire it to buildPropertyFaqs yet.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


STYLE_TAGS = (
    "question_led",
    "landmark_story",
    "value_price_angle",
    "room_by_room_tour",
    "family_practical",
    "executive_diplomat",
    "quick_facts",
)

StyleTag = Literal[
    "question_led",
    "landmark_story",
    "value_price_angle",
    "room_by_room_tour",
    "family_practical",
    "executive_diplomat",
    "quick_facts",
]

TitleFormat = Literal[
    "feature_led",
    "landmark_led",
    "furnished_intent",
    "outdoor_space",
    "two_features",
    "price_led",
    "highly_descriptive",
]


class AiWriterConflict(BaseModel):
    field: str
    form_value: Optional[str] = None
    notes_value: Optional[str] = None
    message: str
    needs_confirmation: bool = True


class AiWriterFactSheet(BaseModel):
    """Normalized facts the model may claim. Anything else is inventing."""

    listing_type: Optional[str] = None
    property_type: Optional[str] = None
    district: Optional[str] = None
    neighborhood: Optional[str] = None
    bedrooms: Optional[int] = None
    bathrooms: Optional[int] = None
    price: Optional[float] = None
    currency: Optional[str] = "USD"
    price_period: Optional[str] = "month"
    furnished: Optional[bool] = None
    pool: Optional[bool] = None
    jacuzzi: Optional[bool] = None
    garden: Optional[bool] = None
    parking: Optional[bool] = None
    balcony: Optional[bool] = None
    kitchen: Optional[bool] = None
    pets_allowed: Optional[bool] = None
    year_built: Optional[int] = None
    plot_area_sqm: Optional[float] = None
    living_area_sqm: Optional[float] = None
    landmark: Optional[str] = None
    listing_code: Optional[str] = None
    # True only when the source price was RWF (converted to USD for copy).
    source_was_rwf: bool = False
    extras: list[str] = Field(default_factory=list)
    raw_notes_summary: Optional[str] = None


class AiWriterTitleOption(BaseModel):
    title: str
    format: TitleFormat | str
    reason: str


class AiWriterChosen(BaseModel):
    title: str
    card_title: str
    h1: str
    slug: str
    seo_title: str
    excerpt: str
    description_markdown: str
    meta_description: str
    faq: list[dict[str, Any]] = Field(default_factory=list)
    internal_links: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    style_tag: StyleTag | str

    @field_validator("slug")
    @classmethod
    def slug_lowercase(cls, v: str) -> str:
        return (v or "").strip().lower()


class AiWriterOutput(BaseModel):
    facts: AiWriterFactSheet
    conflicts: list[AiWriterConflict] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    title_options: list[AiWriterTitleOption] = Field(default_factory=list)
    chosen: Optional[AiWriterChosen] = None
