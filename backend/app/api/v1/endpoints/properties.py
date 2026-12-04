import asyncio
import logging
from datetime import datetime, timezone
from typing import Annotated, Any, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response, status
from slugify import slugify
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_admin, require_staff
from app.database.session import AsyncSessionLocal, get_db
from app.models import Analytics, Property, PropertyImage, PropertyStatusEnum, User
from app.services import crm as crm_svc
from app.services.indexnow import property_urls, submit_research_pages, submit_urls
from app.services.location_counts import sync_location_counts
from app.repositories.property_repository import PropertyRepository
from app.schemas import (
    AdminPropertyDetail,
    PaginatedResponse,
    PropertyCreate,
    PropertyDetail,
    PropertyImageInput,
    PropertyListItem,
    PropertySearchParams,
    PropertyUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/properties", tags=["Properties"])

# Statuses that can appear as the public listing availability badge.
PUBLIC_AVAILABILITY_STATUSES = ("AVAILABLE", "RESERVED", "RENTED", "SOLD", "UNAVAILABLE")


def _normalize_public_availability(
    availability_status: str | None,
    show_availability_badge: bool | None,
) -> tuple[str | None, bool | None]:
    """Validate listing-form availability badge fields."""
    if availability_status is not None:
        status_value = str(availability_status).strip().upper()
        if status_value and status_value not in PUBLIC_AVAILABILITY_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"availability_status must be one of: {', '.join(PUBLIC_AVAILABILITY_STATUSES)}",
            )
        availability_status = status_value or None
    return availability_status, show_availability_badge


def _normalize_images(images: list[Any] | None) -> list[PropertyImageInput] | None:
    if images is None:
        return None
    return [img if isinstance(img, PropertyImageInput) else PropertyImageInput(**img) for img in images]


async def _unique_slug(db: AsyncSession, base_slug: str, exclude_id: UUID | None = None) -> str:
    slug = base_slug
    counter = 1
    while True:
        query = select(Property.id).where(Property.slug == slug)
        if exclude_id:
            query = query.where(Property.id != exclude_id)
        existing = await db.execute(query)
        if existing.scalar_one_or_none() is None:
            return slug
        slug = f"{base_slug}-{counter}"
        counter += 1


def _resolve_property_types(
    property_type_id: UUID | None,
    property_type_ids: list[str] | None,
) -> tuple[UUID | None, list[str]]:
    ids = [str(x) for x in property_type_ids or []]
    primary = property_type_id
    if primary:
        pid = str(primary)
        if pid not in ids:
            ids = [pid, *ids]
    elif ids:
        primary = UUID(ids[0])
    return primary, ids


async def _sync_property_images(db: AsyncSession, prop: Property, images: list[PropertyImageInput] | None) -> None:
    if images is None:
        return

    from app.services.image_rehost import cloudinary_cloud_from_url, rehost_urls

    # Copy third-party / other-Cloudinary links onto our CDN before saving so visitors
    # outside Rwanda (or after a foreign account is disabled) still see the photos.
    raw_urls = [img.url.strip() for img in images if img.url.strip()]
    try:
        hosted = await rehost_urls(raw_urls)
    except ValueError as exc:
        detail = str(exc)
        # Last resort: Media Library links on Cloudinary must never block publish/update
        # when CLOUDINARY_CLOUD_NAME is mis-set (e.g. Render "Root").
        cloudinary_urls = [u for u in raw_urls if cloudinary_cloud_from_url(u)]
        if cloudinary_urls and (
            "Invalid cloud_name" in detail
            or "CLOUDINARY_CLOUD_NAME" in detail
            or "misconfigured" in detail.lower()
        ):
            logger.warning(
                "Saving listing images without rehost after Cloudinary config error: %s",
                detail,
            )
            hosted = {u: u for u in raw_urls}
        else:
            if "CLOUDINARY_CLOUD_NAME" not in detail and "misconfigured" not in detail.lower():
                detail = (
                    f"{detail} Tip: use Upload from your device so the photo is stored on your "
                    "own Cloudinary account."
                )
            raise HTTPException(status_code=400, detail=detail) from exc

    result = await db.execute(select(PropertyImage).where(PropertyImage.property_id == prop.id))
    for img in result.scalars().all():
        await db.delete(img)
    await db.flush()
    for i, img in enumerate(images):
        url = img.url.strip()
        if not url:
            continue
        db.add(
            PropertyImage(
                property_id=prop.id,
                url=hosted.get(url, url),
                alt_text=img.alt_text,
                is_primary=img.is_primary,
                sort_order=img.sort_order if img.sort_order else i,
            )
        )


Facet = tuple[str | None, int | None, str | None]

_pending_facets: set[Facet] = set()
_refresh_running = False


def _schedule_market_refresh(
    background_tasks: BackgroundTasks,
    *,
    location_slug: str | None,
    bedrooms: int | None,
    property_type_slug: str | None,
) -> None:
    """Refresh intents and market snapshots after the response is sent.

    Rebuilding every snapshot takes seconds, so admins shouldn't wait on it. Saves that
    land while a rebuild is running are coalesced into one follow-up pass.
    """
    _pending_facets.add((location_slug, bedrooms, property_type_slug))
    background_tasks.add_task(_drain_market_refresh)


def _dispatch_to_celery(facets: list[Facet]) -> bool:
    try:
        from app.workers.celery_app import rebuild_market_research_task, refresh_intents_for_property_task

        for facet in facets:
            refresh_intents_for_property_task.apply_async(args=facet, retry=False)
        rebuild_market_research_task.apply_async(retry=False)
        return True
    except Exception:
        logger.info("Celery unavailable; refreshing market data in-process")
        return False


async def _drain_market_refresh() -> None:
    global _refresh_running
    if _refresh_running:
        return
    _refresh_running = True
    try:
        while _pending_facets:
            facets = list(_pending_facets)
            _pending_facets.clear()
            # Celery's publish is blocking; keep it off the event loop.
            if await asyncio.to_thread(_dispatch_to_celery, facets):
                continue
            await _refresh_market_data_inline(facets)
        await submit_research_pages()
    finally:
        _refresh_running = False


async def _refresh_market_data_inline(facets: list[Facet]) -> None:
    from app.services.intent_automation import refresh_intents_for_property_facets
    from app.services.research import rebuild_observation_snapshots, rebuild_verified_snapshots

    async with AsyncSessionLocal() as db:
        try:
            for location_slug, bedrooms, property_type_slug in facets:
                await refresh_intents_for_property_facets(
                    db,
                    location_slug=location_slug,
                    bedrooms=bedrooms,
                    property_type_slug=property_type_slug,
                )
            await rebuild_verified_snapshots(db)
            await rebuild_observation_snapshots(db)
            await db.commit()
        except Exception:
            logger.exception("Background market data refresh failed")
            await db.rollback()


def _search_params(
    q: Optional[str] = None,
    listing_type: Optional[str] = None,
    district_id: Optional[UUID] = None,
    neighborhood_id: Optional[UUID] = None,
    neighborhood_slug: Optional[str] = None,
    property_type_id: Optional[UUID] = None,
    property_type_slug: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    bedrooms: Optional[int] = None,
    bathrooms: Optional[int] = None,
    is_featured: Optional[bool] = None,
    is_furnished: Optional[bool] = None,
    has_pool: Optional[bool] = None,
    amenity_slugs: Optional[list[str]] = Query(None),
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
) -> PropertySearchParams:
    return PropertySearchParams(
        q=q, listing_type=listing_type, district_id=district_id, neighborhood_id=neighborhood_id,
        neighborhood_slug=neighborhood_slug, property_type_id=property_type_id, property_type_slug=property_type_slug, min_price=min_price, max_price=max_price,
        bedrooms=bedrooms, bathrooms=bathrooms, is_featured=is_featured, is_furnished=is_furnished,
        has_pool=has_pool, amenity_slugs=amenity_slugs,
        sort_by=sort_by, sort_order=sort_order, page=page, page_size=page_size,
    )


@router.get("", response_model=PaginatedResponse[PropertyListItem])
async def list_properties(
    params: Annotated[PropertySearchParams, Depends(_search_params)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    repo = PropertyRepository(db)
    return await repo.search(params)


@router.get("/manage", response_model=PaginatedResponse[PropertyListItem])
async def list_properties_admin(
    params: Annotated[PropertySearchParams, Depends(_search_params)],
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    repo = PropertyRepository(db)
    return await repo.search(params, published_only=False)


@router.get("/manage/{property_id}", response_model=AdminPropertyDetail)
async def get_property_admin(
    property_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    """Full property detail for staff, including drafts and private admin notes."""
    repo = PropertyRepository(db)
    prop = await repo.get_by_id(property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    return repo._to_admin_detail(prop)


@router.get("/featured", response_model=list[PropertyListItem])
async def featured_properties(
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(6, ge=1, le=24),
    listing_type: Optional[str] = None,
):
    repo = PropertyRepository(db)
    return await repo.get_featured(limit=limit, listing_type=listing_type)


@router.get("/{slug}", response_model=PropertyDetail)
async def get_property(slug: str, db: Annotated[AsyncSession, Depends(get_db)]):
    repo = PropertyRepository(db)
    # Soft-unavailable: rented/sold/archived remain crawlable with clear status.
    prop = await repo.get_by_slug(slug, track_view=False, allow_soft_unavailable=True)
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    # Address / directions and private admin notes are internal (admin + CRM only).
    # crm_notes lives only on AdminPropertyDetail — strip address here for safety.
    return prop.model_copy(update={"address": None})


@router.post("/{slug}/view", status_code=status.HTTP_204_NO_CONTENT)
async def record_property_view(
    slug: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    session_id: Optional[str] = Header(None, alias="X-View-Session"),
):
    """Count a qualified view once per visitor session (dwell reported by the client)."""
    from datetime import datetime, timezone, timedelta

    repo = PropertyRepository(db)
    prop = await repo.get_by_slug(slug, track_view=False, allow_soft_unavailable=True)
    if not prop or not prop.is_available:
        raise HTTPException(status_code=404, detail="Property not found")

    visitor = (session_id or "").strip()[:100] or None
    if not visitor:
        # Fall back to a coarse fingerprint so anonymous clients still dedupe lightly
        ua = (request.headers.get("user-agent") or "")[:80]
        ip = request.client.host if request.client else ""
        visitor = f"{ip}:{ua}"[:100]

    since = datetime.now(timezone.utc) - timedelta(hours=12)
    existing = await db.execute(
        select(Analytics.id).where(
            Analytics.event_type == "property_view",
            Analytics.entity_id == str(prop.id),
            Analytics.session_id == visitor,
            Analytics.created_at >= since,
        ).limit(1)
    )
    if existing.scalar_one_or_none():
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    db.add(
        Analytics(
            event_type="property_view",
            entity_type="property",
            entity_id=str(prop.id),
            session_id=visitor,
            ip_address=request.client.host if request.client else None,
            user_agent=(request.headers.get("user-agent") or "")[:500] or None,
        )
    )
    await repo.increment_views(prop.id)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{slug}/related", response_model=PaginatedResponse[PropertyListItem])
async def related_properties(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=24),
):
    repo = PropertyRepository(db)
    prop = await repo.get_by_slug(slug, track_view=False, allow_soft_unavailable=True)
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    db_prop = await repo.get_by_id(prop.id)
    return await repo.get_related(db_prop, page=page, page_size=page_size)


@router.get("/{slug}/related-searches")
async def related_rental_searches(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(6, ge=1, le=6),
):
    """Related /rentals/... searches for a property detail page (max 6)."""
    from app.services.search_intent import related_intents_for_property

    repo = PropertyRepository(db)
    prop = await repo.get_by_slug(slug, track_view=False, allow_soft_unavailable=True)
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    db_prop = await repo.get_by_id(prop.id)
    if not db_prop:
        raise HTTPException(status_code=404, detail="Property not found")
    items = await related_intents_for_property(db, db_prop, limit=limit)
    return {"items": items, "count": len(items)}


@router.post("", response_model=PropertyListItem, status_code=status.HTTP_201_CREATED)
async def create_property(
    data: PropertyCreate,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    from app.models import ListingType
    from app.services.fx import get_default_fx_provider, resolve_property_usd_fields, store_rate

    slug = data.slug or slugify(data.title)
    slug = await _unique_slug(db, slug)
    status_enum = PropertyStatusEnum(data.status)
    published_at = datetime.now(timezone.utc) if status_enum == PropertyStatusEnum.PUBLISHED else None
    primary_type_id, type_ids = _resolve_property_types(data.property_type_id, data.property_type_ids)

    fx = await get_default_fx_provider().get_rate("USD", "RWF")
    await store_rate(db, fx)
    usd_fields = resolve_property_usd_fields(data.price, data.currency, fx)

    availability_status, show_badge = _normalize_public_availability(
        data.availability_status, data.show_availability_badge
    )
    if show_badge and not availability_status:
        availability_status = "AVAILABLE"

    prop = Property(
        title=data.title,
        slug=slug,
        description=data.description,
        short_description=data.short_description,
        listing_type=ListingType(data.listing_type),
        status=status_enum,
        price=data.price,
        previous_price=data.previous_price,
        price_period=data.price_period or None,
        published_at=published_at,
        currency=data.currency,
        bedrooms=data.bedrooms,
        bathrooms=data.bathrooms,
        area_sqm=data.area_sqm,
        lot_size_sqm=data.lot_size_sqm,
        year_built=data.year_built,
        listing_code=(data.listing_code.strip().upper() if data.listing_code and data.listing_code.strip() else None),
        district_id=data.district_id,
        neighborhood_id=data.neighborhood_id,
        property_type_id=primary_type_id,
        property_type_ids=type_ids,
        agent_id=data.agent_id,
        is_featured=data.is_featured,
        is_premium=data.is_premium,
        is_furnished=data.is_furnished,
        has_title_deed=data.has_title_deed,
        badge_label=data.badge_label,
        address=(data.address.strip() if data.address and data.address.strip() else None),
        crm_notes=(data.crm_notes.strip() if data.crm_notes and data.crm_notes.strip() else None),
        latitude=data.latitude,
        longitude=data.longitude,
        realtor_name=data.realtor_name,
        whatsapp=data.whatsapp,
        has_balcony=data.has_balcony,
        has_kitchen=data.has_kitchen,
        has_pool=data.has_pool,
        has_parking=data.has_parking,
        has_jacuzzi=data.has_jacuzzi,
        has_garden=data.has_garden,
        pets_allowed=data.pets_allowed,
        show_features_table=data.show_features_table,
        availability_status=availability_status or "AVAILABLE",
        show_availability_badge=bool(show_badge),
        meta_title=data.meta_title,
        meta_description=data.meta_description,
        data_source_kind="verified_kigali_rent",
        last_verified_at=published_at or datetime.now(timezone.utc),
        **usd_fields,
    )
    db.add(prop)
    await db.flush()
    await _sync_property_images(db, prop, data.images)
    await sync_location_counts(db)
    await db.commit()
    nslug = None
    tslug = None
    if prop.neighborhood_id:
        from app.models import Neighborhood
        n = await db.get(Neighborhood, prop.neighborhood_id)
        nslug = n.slug if n else None
    if prop.property_type_id:
        from app.models import PropertyType
        t = await db.get(PropertyType, prop.property_type_id)
        tslug = t.slug if t else None
    _schedule_market_refresh(background_tasks, location_slug=nslug, bedrooms=prop.bedrooms, property_type_slug=tslug)
    if prop.status == PropertyStatusEnum.PUBLISHED:
        background_tasks.add_task(submit_urls, property_urls(prop.slug))
    repo = PropertyRepository(db)
    result = await repo.get_by_id(prop.id)
    return repo._to_list_item(result)


@router.patch("/{property_id}", response_model=PropertyListItem)
async def update_property(
    property_id: UUID,
    data: PropertyUpdate,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    from app.models import ListingType

    repo = PropertyRepository(db)
    prop = await repo.get_by_id(property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")

    old_slug = prop.slug
    was_published = prop.status == PropertyStatusEnum.PUBLISHED
    updates = data.model_dump(exclude_unset=True)
    images = _normalize_images(updates.pop("images", None))
    list_as_new = bool(updates.pop("list_as_new", False))
    if "listing_type" in updates:
        updates["listing_type"] = ListingType(updates["listing_type"])
    if "status" in updates:
        status_enum = PropertyStatusEnum(updates["status"])
        updates["status"] = status_enum
        if status_enum == PropertyStatusEnum.PUBLISHED and not prop.published_at:
            updates["published_at"] = datetime.now(timezone.utc)
    if list_as_new:
        now = datetime.now(timezone.utc)
        updates["created_at"] = now
        updates["updated_at"] = now
        updates["last_verified_at"] = now
        next_status = updates.get("status", prop.status)
        if next_status == PropertyStatusEnum.PUBLISHED:
            updates["published_at"] = now
    if "title" in updates and "slug" not in updates:
        updates["slug"] = await _unique_slug(db, slugify(updates["title"]), exclude_id=property_id)
    if "slug" in updates:
        updates["slug"] = await _unique_slug(db, updates["slug"], exclude_id=property_id)
    if "price_period" in updates and not updates["price_period"]:
        updates["price_period"] = None
    if "price" in updates and "previous_price" not in updates:
        new_price = updates["price"]
        if prop.price is not None and new_price is not None and float(new_price) < float(prop.price):
            updates["previous_price"] = float(prop.price)
    if "property_type_ids" in updates or "property_type_id" in updates:
        primary_type_id, type_ids = _resolve_property_types(
            updates.get("property_type_id", prop.property_type_id),
            updates.get("property_type_ids", prop.property_type_ids),
        )
        updates["property_type_id"] = primary_type_id
        updates["property_type_ids"] = type_ids

    for text_field in ("address", "crm_notes"):
        if text_field in updates and isinstance(updates[text_field], str):
            updates[text_field] = updates[text_field].strip() or None

    if "availability_status" in updates or "show_availability_badge" in updates:
        next_status, next_show = _normalize_public_availability(
            updates.pop("availability_status", prop.availability_status),
            updates.pop(
                "show_availability_badge",
                getattr(prop, "show_availability_badge", False),
            ),
        )
        show_badge = bool(next_show)
        if show_badge:
            status_value = next_status or "AVAILABLE"
            if prop.in_crm:
                crm_svc.set_availability(db, prop, status_value, user=user)
            else:
                prop.availability_status = status_value
                prop.availability_updated_at = datetime.now(timezone.utc)
            prop.show_availability_badge = True
        else:
            prop.show_availability_badge = False

    old_price, old_currency = prop.price, prop.currency
    for field, value in updates.items():
        setattr(prop, field, value)
    if prop.in_crm and (prop.price, prop.currency) != (old_price, old_currency):
        crm_svc.log_activity(
            db, crm_svc.Event.PRICE_CHANGED,
            f"{prop.crm_ref or prop.title}: price {old_price:,.0f} {old_currency} → {prop.price:,.0f} {prop.currency}",
            user=user, property_id=prop.id, landlord_id=prop.landlord_id,
            meta={"from": {"price": old_price, "currency": old_currency}, "to": {"price": prop.price, "currency": prop.currency}},
        )

    if "price" in updates or "currency" in updates or "status" in updates:
        from app.services.fx import get_default_fx_provider, resolve_property_usd_fields, store_rate

        fx = await get_default_fx_provider().get_rate("USD", "RWF")
        await store_rate(db, fx)
        usd_fields = resolve_property_usd_fields(prop.price, prop.currency, fx)
        for k, v in usd_fields.items():
            setattr(prop, k, v)
        if prop.status == PropertyStatusEnum.PUBLISHED:
            prop.last_verified_at = datetime.now(timezone.utc)
            prop.data_source_kind = prop.data_source_kind or "verified_kigali_rent"

    await db.flush()
    if images is not None:
        await _sync_property_images(db, prop, images)
    await sync_location_counts(db)
    await db.commit()
    nslug = prop.neighborhood.slug if prop.neighborhood else None
    tslug = prop.property_type.slug if prop.property_type else None
    _schedule_market_refresh(background_tasks, location_slug=nslug, bedrooms=prop.bedrooms, property_type_slug=tslug)
    if was_published or prop.status == PropertyStatusEnum.PUBLISHED:
        background_tasks.add_task(submit_urls, property_urls(prop.slug, old_slug))
    result = await repo.get_by_id(property_id)
    return repo._to_list_item(result)


@router.delete("/{property_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_property(
    property_id: UUID,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_admin)],
):
    repo = PropertyRepository(db)
    prop = await repo.get_by_id(property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    deleted_slug = prop.slug if prop.status == PropertyStatusEnum.PUBLISHED else None
    await db.delete(prop)
    await sync_location_counts(db)
    await db.commit()
    _schedule_market_refresh(background_tasks, location_slug=None, bedrooms=None, property_type_slug=None)
    if deleted_slug:
        background_tasks.add_task(submit_urls, property_urls(deleted_slug))
    return None
