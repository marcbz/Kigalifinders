"""HTTP request/response contracts for the AI Writing Assistant API.

Generate/extract endpoints (step 3) reuse these shapes. Step 2 exposes
retrieval context, settings, and the one-time broken-link audit tool.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.services.ai_writer.schema import (
    AiWriterChosen,
    AiWriterConflict,
    AiWriterFactSheet,
    AiWriterOutput,
    AiWriterTitleOption,
    StyleTag,
)
from app.services.ai_writer.validator import AiWriterSiteSettings


class AiWriterFormSnapshot(BaseModel):
    """Form fields the writer reads (mirrors the admin property form)."""

    property_id: Optional[UUID] = None
    title: Optional[str] = None
    slug: Optional[str] = None
    listing_type: Optional[str] = "rent"
    status: Optional[str] = None
    property_type: Optional[str] = None
    property_type_id: Optional[UUID] = None
    district: Optional[str] = None
    district_id: Optional[UUID] = None
    neighborhood: Optional[str] = None
    neighborhood_id: Optional[UUID] = None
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
    listing_code: Optional[str] = None
    landmark: Optional[str] = None
    raw_notes: Optional[str] = None


class CandidateLink(BaseModel):
    url: str
    title: Optional[str] = None
    reason: str
    score: float = 0.0
    kind: Literal["property", "rentals", "research"] = "property"


class RecentNeighborhoodTitle(BaseModel):
    title: str
    slug: Optional[str] = None
    style_tag: Optional[str] = None
    property_id: Optional[UUID] = None


class AiWriterRetrievalContext(BaseModel):
    """Everything the model may use for links and anti-duplication."""

    allowlist_urls: list[str]
    offered_links_log: list[str]
    candidate_links: list[CandidateLink]
    published_titles: list[str]
    recent_neighborhood_titles: list[RecentNeighborhoodTitle]
    settings: AiWriterSiteSettings
    usd_to_rwf_rate: float = 1450.0
    exclude_property_url: Optional[str] = None


class AiWriterContextRequest(BaseModel):
    form: AiWriterFormSnapshot


class AiWriterContextResponse(BaseModel):
    retrieval: AiWriterRetrievalContext


class AiWriterSettingsPayload(BaseModel):
    contact_name: str = "Ishimwe Marcel, Kigali Rent"
    phone: str = "+250 784 806 641"
    email: str = "support@kigalirent.com"
    website: str = "kigalirent.com"
    closing_line: str = "This property is listed through Oakland Estates Ltd."
    usd_to_rwf_rate: float = 1450.0
    listing_id_format_note: str = "[month initial][day][letter] e.g. S22A"


class AiWriterExtractRequest(BaseModel):
    form: AiWriterFormSnapshot
    confirmations: dict[str, Any] = Field(default_factory=dict)


class AiWriterExtractResponse(BaseModel):
    facts: AiWriterFactSheet
    conflicts: list[AiWriterConflict] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    needs_confirmation: bool = False


class AiWriterTitlesRequest(BaseModel):
    form: AiWriterFormSnapshot
    facts: AiWriterFactSheet
    style_tag: Optional[StyleTag | str] = None


class AiWriterTitlesResponse(BaseModel):
    title_options: list[AiWriterTitleOption]
    assumptions: list[str] = Field(default_factory=list)


# Fields the admin can regenerate without rewriting the whole listing.
AiWriterSection = Literal[
    "title",
    "slug",
    "excerpt",
    "description",
    "meta_title",
    "meta_description",
]


class AiWriterGenerateRequest(BaseModel):
    form: AiWriterFormSnapshot
    facts: AiWriterFactSheet
    chosen_title: str
    title_format: Optional[str] = None
    style_tag: Optional[StyleTag | str] = None
    previous_output: Optional[AiWriterChosen] = None
    previous_style_tag: Optional[str] = None
    append_id_to_card_title: bool = False
    # When set with previous_output, only rewrite these sections (keeps the rest).
    regenerate_sections: list[AiWriterSection] = Field(default_factory=list)


class AiWriterGenerateResponse(BaseModel):
    output: AiWriterOutput
    validation: dict[str, Any]
    offered_links_log: list[str] = Field(default_factory=list)
    generation_id: Optional[UUID] = None
    retries_used: int = 0


class AiWriterHistoryItem(BaseModel):
    id: UUID
    property_id: Optional[UUID] = None
    created_by: Optional[UUID] = None
    step: str
    style_tag: Optional[str] = None
    created_at: datetime
    model_name: Optional[str] = None
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    cost_usd: Optional[float] = None


class BrokenLinkHit(BaseModel):
    property_id: UUID
    property_slug: str
    property_title: str
    url: str
    status_code: Optional[int] = None
    error: Optional[str] = None


class LinkAuditResponse(BaseModel):
    scanned_properties: int
    links_checked: int
    broken: list[BrokenLinkHit]
    checked_at: datetime
