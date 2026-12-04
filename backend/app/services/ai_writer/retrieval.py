"""Build the link allowlist and ranked candidate links for the AI writer.

Allowlist sources (step 2):
- Published property URLs from the DB (never Draft/Archived)
- Locs from /sitemap-rentals.xml and /sitemap-research.xml (cached 10 minutes)
Exclude the listing's own URL.
"""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from typing import Optional
from uuid import UUID
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models import AiWriterGeneration, Property, PropertyStatusEnum
from app.services.ai_writer.contracts import (
    AiWriterFormSnapshot,
    AiWriterRetrievalContext,
    CandidateLink,
    RecentNeighborhoodTitle,
)
from app.services.ai_writer.settings import load_ai_writer_settings, to_site_settings
from app.services.indexnow import site_url

logger = logging.getLogger(__name__)

SITEMAP_CACHE_SECONDS = 10 * 60
_sitemap_cache: dict[str, tuple[float, list[str]]] = {}

RESEARCH_FALLBACK_PATHS = [
    "/research/kigali-rental-market",
    "/research/kigali-rental-market/prices",
    "/research/kigali-rental-market/neighborhoods",
    "/research/kigali-rental-market/compare",
    "/research/kigali-rental-market/trends",
    "/research/kigali-rental-market/methodology",
    "/research/kigali-rental-market/sources",
    "/research/kigali-rental-market/reports",
]

MARKDOWN_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
BARE_URL_RE = re.compile(r"https?://[^\s\)\]<>\"']+", re.IGNORECASE)
PATH_ONLY_RE = re.compile(r"(?<![`\w])(/[a-z0-9][a-z0-9\-_/]*)", re.IGNORECASE)


def property_public_url(slug: str) -> str:
    return site_url(f"/properties/{slug}")


def property_public_path(slug: str) -> str:
    return f"/properties/{slug}"


def normalize_allowlist_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if raw.startswith("/"):
        return raw.rstrip("/") or "/"
    parsed = urlparse(raw)
    if not parsed.scheme:
        path = raw if raw.startswith("/") else f"/{raw}"
        return path.rstrip("/") or "/"
    path = (parsed.path or "/").rstrip("/") or "/"
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}"


def _paths_and_absolute(urls: list[str]) -> list[str]:
    """Store both absolute and path-only forms so the model can use either."""
    out: list[str] = []
    seen: set[str] = set()
    for u in urls:
        norm = normalize_allowlist_url(u)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(norm)
        if norm.startswith("http"):
            path = urlparse(norm).path.rstrip("/") or "/"
            if path not in seen:
                seen.add(path)
                out.append(path)
        else:
            abs_u = site_url(norm)
            abs_n = normalize_allowlist_url(abs_u)
            if abs_n not in seen:
                seen.add(abs_n)
                out.append(abs_n)
    return out


async def _fetch_sitemap_locs(path: str) -> list[str]:
    """Fetch and cache locs from a public sitemap XML path."""
    now = time.monotonic()
    cached = _sitemap_cache.get(path)
    if cached and now - cached[0] < SITEMAP_CACHE_SECONDS:
        return list(cached[1])

    url = site_url(path)
    locs: list[str] = []
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            # Handle default and custom namespaces
            for el in root.iter():
                if el.tag.endswith("loc") and el.text:
                    locs.append(el.text.strip())
    except Exception as exc:  # noqa: BLE001 — fall back gracefully
        logger.warning("ai_writer sitemap fetch failed for %s: %s", url, exc)
        locs = []

    _sitemap_cache[path] = (now, locs)
    return list(locs)


def clear_sitemap_cache() -> None:
    _sitemap_cache.clear()


async def fetch_rentals_and_research_urls() -> tuple[list[str], list[str]]:
    rentals = await _fetch_sitemap_locs("/sitemap-rentals.xml")
    research = await _fetch_sitemap_locs("/sitemap-research.xml")
    if not research:
        research = [site_url(p) for p in RESEARCH_FALLBACK_PATHS]
    return rentals, research


async def load_published_properties(db: AsyncSession) -> list[Property]:
    result = await db.execute(
        select(Property)
        .options(
            selectinload(Property.neighborhood),
            selectinload(Property.property_type),
            selectinload(Property.district),
        )
        .where(Property.status == PropertyStatusEnum.PUBLISHED)
        .order_by(Property.updated_at.desc())
    )
    return list(result.scalars().all())


def _score_property(
    prop: Property,
    *,
    neighborhood_id: Optional[UUID],
    bedrooms: Optional[int],
    property_type_id: Optional[UUID],
    property_type_name: Optional[str],
) -> tuple[float, str]:
    score = 0.0
    reasons: list[str] = []
    if neighborhood_id and prop.neighborhood_id == neighborhood_id:
        score += 50
        reasons.append("same neighborhood")
    if (
        bedrooms is not None
        and prop.bedrooms is not None
        and abs(prop.bedrooms - bedrooms) <= 1
    ):
        score += 20 if prop.bedrooms == bedrooms else 10
        reasons.append("similar bedrooms")
    if property_type_id and prop.property_type_id == property_type_id:
        score += 25
        reasons.append("same property type")
    elif (
        property_type_name
        and prop.property_type
        and prop.property_type.name
        and prop.property_type.name.lower() == property_type_name.lower()
    ):
        score += 25
        reasons.append("same property type")
    return score, ", ".join(reasons) or "published listing"


def _pick_rentals_category(
    rentals_urls: list[str],
    *,
    neighborhood: Optional[str],
    property_type: Optional[str],
) -> Optional[CandidateLink]:
    paths = [(normalize_allowlist_url(u), u) for u in rentals_urls]
    hood = (neighborhood or "").strip().lower().replace(" ", "-")
    ptype = (property_type or "").strip().lower()

    # Prefer /rentals/{hood} then /rentals/.../{type} then any /rentals/
    for path, original in paths:
        if hood and path.rstrip("/").endswith(f"/rentals/{hood}"):
            return CandidateLink(
                url=path if path.startswith("/") else original,
                title=f"{neighborhood} rentals",
                reason="rentals category for neighborhood",
                score=40,
                kind="rentals",
            )
    for path, original in paths:
        if ptype and ptype in path and "/rentals/" in path:
            return CandidateLink(
                url=path if path.startswith("/") else urlparse(original).path,
                title=f"{property_type} rentals",
                reason="rentals category for property type",
                score=30,
                kind="rentals",
            )
    for path, original in paths:
        if "/rentals/" in path:
            return CandidateLink(
                url=path if path.startswith("/") else urlparse(original).path or original,
                title="Kigali rentals",
                reason="rentals category page",
                score=15,
                kind="rentals",
            )
    return None


def _pick_research_page(research_urls: list[str]) -> Optional[CandidateLink]:
    preferred = "/research/kigali-rental-market/prices"
    for u in research_urls:
        path = normalize_allowlist_url(u)
        p = path if path.startswith("/") else urlparse(u).path
        if p.rstrip("/").endswith(preferred):
            return CandidateLink(
                url=preferred,
                title="Kigali rental market prices",
                reason="research prices page",
                score=35,
                kind="research",
            )
    if research_urls:
        u = research_urls[0]
        path = normalize_allowlist_url(u)
        return CandidateLink(
            url=path if path.startswith("/") else urlparse(u).path or u,
            title="Kigali rental market research",
            reason="research page",
            score=20,
            kind="research",
        )
    return CandidateLink(
        url=preferred,
        title="Kigali rental market prices",
        reason="research prices page (fallback)",
        score=20,
        kind="research",
    )


async def recent_neighborhood_titles(
    db: AsyncSession,
    *,
    neighborhood_id: Optional[UUID],
    limit: int = 10,
) -> list[RecentNeighborhoodTitle]:
    if not neighborhood_id:
        return []

    result = await db.execute(
        select(Property)
        .where(
            Property.neighborhood_id == neighborhood_id,
            Property.status == PropertyStatusEnum.PUBLISHED,
        )
        .order_by(Property.updated_at.desc())
        .limit(limit)
    )
    props = list(result.scalars().all())
    prop_ids = [p.id for p in props]

    style_by_prop: dict[UUID, str] = {}
    if prop_ids:
        gen_result = await db.execute(
            select(AiWriterGeneration)
            .where(
                AiWriterGeneration.property_id.in_(prop_ids),
                AiWriterGeneration.style_tag.is_not(None),
            )
            .order_by(AiWriterGeneration.created_at.desc())
        )
        for gen in gen_result.scalars().all():
            if gen.property_id and gen.property_id not in style_by_prop and gen.style_tag:
                style_by_prop[gen.property_id] = gen.style_tag

    return [
        RecentNeighborhoodTitle(
            title=p.title,
            slug=p.slug,
            style_tag=style_by_prop.get(p.id),
            property_id=p.id,
        )
        for p in props
    ]


async def build_retrieval_context(
    db: AsyncSession,
    form: AiWriterFormSnapshot,
) -> AiWriterRetrievalContext:
    settings_payload = await load_ai_writer_settings(db)
    published = await load_published_properties(db)
    rentals_urls, research_urls = await fetch_rentals_and_research_urls()

    exclude_url: Optional[str] = None
    exclude_path: Optional[str] = None
    if form.slug:
        exclude_url = property_public_url(form.slug)
        exclude_path = property_public_path(form.slug)
    elif form.property_id:
        for p in published:
            if p.id == form.property_id and p.slug:
                exclude_url = property_public_url(p.slug)
                exclude_path = property_public_path(p.slug)
                break

    property_urls: list[str] = []
    candidates: list[CandidateLink] = []
    for prop in published:
        if not prop.slug:
            continue
        path = property_public_path(prop.slug)
        abs_u = property_public_url(prop.slug)
        if exclude_path and path == exclude_path:
            continue
        if form.property_id and prop.id == form.property_id:
            continue
        property_urls.extend([path, abs_u])
        score, reason = _score_property(
            prop,
            neighborhood_id=form.neighborhood_id,
            bedrooms=form.bedrooms,
            property_type_id=form.property_type_id,
            property_type_name=form.property_type,
        )
        if score > 0:
            candidates.append(
                CandidateLink(
                    url=path,
                    title=prop.title,
                    reason=reason,
                    score=score,
                    kind="property",
                )
            )

    candidates.sort(key=lambda c: c.score, reverse=True)
    top_properties = candidates[:8]

    rentals_cand = _pick_rentals_category(
        rentals_urls,
        neighborhood=form.neighborhood,
        property_type=form.property_type,
    )
    research_cand = _pick_research_page(research_urls)

    ranked: list[CandidateLink] = list(top_properties)
    if rentals_cand:
        ranked.append(rentals_cand)
    if research_cand:
        ranked.append(research_cand)

    allowlist_raw = [
        *property_urls,
        *rentals_urls,
        *research_urls,
        *[c.url for c in ranked],
        *[site_url(p) for p in RESEARCH_FALLBACK_PATHS],
    ]
    # Drop the listing's own URL from the allowlist entirely
    filtered = []
    for u in allowlist_raw:
        n = normalize_allowlist_url(u)
        if not n:
            continue
        if exclude_path and (
            n == exclude_path or n.endswith(exclude_path) or urlparse(n).path.rstrip("/") == exclude_path
        ):
            continue
        if exclude_url and normalize_allowlist_url(exclude_url) == n:
            continue
        filtered.append(u)

    allowlist = _paths_and_absolute(filtered)
    offered_log = sorted(set(allowlist))

    titles = [p.title for p in published if p.title]
    recent = await recent_neighborhood_titles(db, neighborhood_id=form.neighborhood_id)

    return AiWriterRetrievalContext(
        allowlist_urls=allowlist,
        offered_links_log=offered_log,
        candidate_links=ranked,
        published_titles=titles[:200],
        recent_neighborhood_titles=recent,
        settings=to_site_settings(settings_payload),
        usd_to_rwf_rate=float(settings_payload.usd_to_rwf_rate),
        exclude_property_url=exclude_url,
    )


def extract_internal_urls_from_html_or_markdown(text: str) -> list[str]:
    """Pull hrefs / markdown links / path-only URLs from a stored description."""
    if not text:
        return []
    found: list[str] = []
    for m in MARKDOWN_LINK_RE.finditer(text):
        found.append(m.group(2).strip())
    # HTML hrefs
    for m in re.finditer(r"""href=["']([^"']+)["']""", text, re.I):
        found.append(m.group(1).strip())
    for m in BARE_URL_RE.finditer(MARKDOWN_LINK_RE.sub(" ", text)):
        found.append(m.group(0).strip().rstrip(".,);"))
    for m in PATH_ONLY_RE.finditer(text):
        found.append(m.group(1))

    site = settings.PUBLIC_SITE_URL.rstrip("/").lower()
    internal: list[str] = []
    seen: set[str] = set()
    for u in found:
        if not u or u.startswith("#") or u.startswith("mailto:") or u.startswith("tel:"):
            continue
        if u.startswith("/"):
            key = u.split("?")[0].rstrip("/") or "/"
        elif u.lower().startswith(site):
            key = urlparse(u).path.rstrip("/") or "/"
        elif u.startswith("http"):
            # External — skip for this audit (only internal site links)
            continue
        else:
            continue
        if key not in seen:
            seen.add(key)
            internal.append(key)
    return internal
