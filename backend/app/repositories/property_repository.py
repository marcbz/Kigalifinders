from math import ceil
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Amenity,
    Agent,
    District,
    ListingType,
    Neighborhood,
    Property,
    PropertyImage,
    PropertyStatusEnum,
    PropertyType,
)
from app.schemas import (
    AdminPropertyDetail,
    PaginatedResponse,
    PropertyDetail,
    PropertyImageResponse,
    PropertyListItem,
    PropertySearchParams,
)
from app.core.neighborhood_groups import expanded_neighborhood_slugs

PUBLIC_AVAILABILITY_STATUSES = ("AVAILABLE", "RESERVED", "RENTED", "SOLD", "UNAVAILABLE")


def public_availability_status(prop: Property) -> str:
    """Customer-facing availability for every public listing."""
    raw = (getattr(prop, "availability_status", None) or "AVAILABLE").upper()
    status = prop.status
    if status == PropertyStatusEnum.SOLD:
        return "SOLD"
    if status == PropertyStatusEnum.RENTED:
        return "SOLD" if raw == "SOLD" else "RENTED"
    if status != PropertyStatusEnum.PUBLISHED:
        if raw in ("RESERVED", "RENTED", "SOLD", "UNAVAILABLE"):
            return raw
        return "UNAVAILABLE"
    if raw in PUBLIC_AVAILABILITY_STATUSES:
        return raw
    return "AVAILABLE"


def _filterable_usd_price():
    """USD amount used for public price-range filters (UI ranges are in USD)."""
    return func.coalesce(
        Property.usd_price,
        case((func.upper(Property.currency) == "USD", Property.price), else_=None),
    )


class PropertyRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    def _base_query(self):
        # List cards only need location + primary image — skip amenities/agent (detail-only).
        return select(Property).options(
            selectinload(Property.district),
            selectinload(Property.neighborhood),
            selectinload(Property.property_type),
            selectinload(Property.images),
        )

    def _detail_query(self):
        return select(Property).options(
            selectinload(Property.district),
            selectinload(Property.neighborhood),
            selectinload(Property.property_type),
            selectinload(Property.images),
            selectinload(Property.amenities),
            selectinload(Property.agent).selectinload(Agent.user),
        )

    def _to_list_item(self, prop: Property) -> PropertyListItem:
        primary_img = next((img for img in prop.images if img.is_primary), None)
        if not primary_img and prop.images:
            primary_img = prop.images[0]
        primary = primary_img.url if primary_img else None
        primary_alt = primary_img.alt_text if primary_img else None
        return PropertyListItem(
            id=prop.id,
            title=prop.title,
            slug=prop.slug,
            short_description=prop.short_description,
            listing_type=prop.listing_type.value,
            status=prop.status.value,
            price=prop.price,
            previous_price=prop.previous_price,
            price_period=prop.price_period,
            currency=prop.currency,
            bedrooms=prop.bedrooms,
            bathrooms=prop.bathrooms,
            area_sqm=prop.area_sqm,
            lot_size_sqm=prop.lot_size_sqm,
            is_featured=prop.is_featured,
            is_premium=prop.is_premium,
            is_furnished=prop.is_furnished,
            has_title_deed=prop.has_title_deed,
            badge_label=prop.badge_label,
            district_id=prop.district_id,
            neighborhood_id=prop.neighborhood_id,
            district_name=prop.district.name if prop.district else None,
            neighborhood_name=prop.neighborhood.name if prop.neighborhood else None,
            property_type_name=prop.property_type.name if prop.property_type else None,
            property_type_ids=[str(x) for x in (prop.property_type_ids or [])],
            primary_image=primary,
            primary_image_alt=primary_alt,
            latitude=prop.latitude,
            longitude=prop.longitude,
            realtor_name=prop.realtor_name,
            whatsapp=prop.whatsapp,
            has_balcony=prop.has_balcony,
            has_kitchen=prop.has_kitchen,
            has_pool=prop.has_pool,
            has_parking=prop.has_parking,
            has_jacuzzi=prop.has_jacuzzi,
            has_garden=prop.has_garden,
            pets_allowed=prop.pets_allowed,
            show_features_table=prop.show_features_table,
            views_count=prop.views_count,
            published_at=prop.published_at,
            created_at=prop.created_at,
            usd_price=prop.usd_price if prop.usd_price is not None else (
                prop.price if (prop.currency or "USD").upper() == "USD" else None
            ),
            original_price=prop.original_price,
            original_currency=prop.original_currency,
            last_verified_at=prop.last_verified_at,
            updated_at=prop.updated_at,
            data_source_kind=getattr(prop, "data_source_kind", None) or "verified_kigali_rent",
            availability_note=(
                None
                if prop.status == PropertyStatusEnum.PUBLISHED
                else "This property is no longer verified as available."
            ),
            crm_available=public_availability_status(prop) == "AVAILABLE",
            crm_availability_status=public_availability_status(prop),
        )

    def _to_detail(self, prop: Property) -> PropertyDetail:
        item = self._to_list_item(prop)
        agent_name = None
        agent_phone = None
        if prop.agent and prop.agent.user:
            agent_name = prop.agent.user.full_name
            agent_phone = prop.agent.user.phone
        return PropertyDetail(
            **item.model_dump(),
            description=prop.description,
            address=prop.address,
            year_built=prop.year_built,
            listing_code=getattr(prop, "listing_code", None),
            parking_spaces=prop.parking_spaces,
            floors=prop.floors,
            virtual_tour_url=prop.virtual_tour_url,
            floor_plan_url=prop.floor_plan_url,
            tour_360_url=prop.tour_360_url,
            meta_title=prop.meta_title,
            meta_description=prop.meta_description,
            images=[PropertyImageResponse.model_validate(img) for img in prop.images],
            amenities=[a.name for a in prop.amenities],
            agent_name=agent_name,
            agent_phone=agent_phone,
            exchange_rate=prop.exchange_rate,
            exchange_rate_date=prop.exchange_rate_date,
            exchange_rate_source=prop.exchange_rate_source,
            is_available=prop.status == PropertyStatusEnum.PUBLISHED,
        )

    def _to_admin_detail(self, prop: Property) -> AdminPropertyDetail:
        """Staff serializer including private notes. Never use for public endpoints."""
        detail = self._to_detail(prop)
        return AdminPropertyDetail(
            **detail.model_dump(),
            crm_notes=prop.crm_notes,
            availability_status=prop.availability_status or "AVAILABLE",
            show_availability_badge=bool(getattr(prop, "show_availability_badge", False)),
        )

    async def _resolve_neighborhood_ids(
        self,
        neighborhood_id: UUID | None,
        neighborhood_slug: str | None,
    ) -> list[UUID] | None:
        slug = neighborhood_slug.lower() if neighborhood_slug else None
        if neighborhood_id and not slug:
            result = await self.db.execute(
                select(Neighborhood.slug).where(Neighborhood.id == neighborhood_id)
            )
            slug = result.scalar_one_or_none()

        if not slug:
            return [neighborhood_id] if neighborhood_id else None

        slugs = expanded_neighborhood_slugs(slug)
        result = await self.db.execute(
            select(Neighborhood.id).where(Neighborhood.slug.in_(slugs), Neighborhood.is_active == True)
        )
        ids = list(result.scalars().all())
        return ids if ids else None

    async def search(self, params: PropertySearchParams, published_only: bool = True) -> PaginatedResponse[PropertyListItem]:
        query = self._base_query()

        if published_only:
            query = query.where(Property.status == PropertyStatusEnum.PUBLISHED)

        if params.q:
            term = f"%{params.q}%"
            text_match = [Property.title.ilike(term), Property.description.ilike(term)]
            if not published_only:
                text_match.append(Property.address.ilike(term))
            query = query.where(or_(*text_match))
        if params.listing_type:
            lt = params.listing_type.lower()
            if lt == ListingType.FURNISHED.value:
                query = query.where(
                    or_(
                        Property.listing_type == ListingType.FURNISHED,
                        Property.is_furnished.is_(True),
                    )
                )
            elif lt == "unfurnished":
                query = query.where(
                    Property.is_furnished.is_(False),
                    Property.listing_type != ListingType.FURNISHED,
                )
            elif lt == ListingType.RENT.value:
                # Furnished rentals are stored as listing_type=furnished but belong in "For Rent".
                query = query.where(
                    Property.listing_type.in_([ListingType.RENT, ListingType.FURNISHED])
                )
            else:
                query = query.where(Property.listing_type == ListingType(lt))
        if params.district_id:
            query = query.where(Property.district_id == params.district_id)
        neighborhood_ids = await self._resolve_neighborhood_ids(
            params.neighborhood_id, params.neighborhood_slug
        )
        if neighborhood_ids:
            query = query.where(Property.neighborhood_id.in_(neighborhood_ids))
        if params.property_type_id:
            type_id = params.property_type_id
            type_id_str = str(type_id)
            query = query.where(
                or_(
                    Property.property_type_id == type_id,
                    Property.property_type_ids.contains([type_id_str]),
                )
            )
        elif params.property_type_slug:
            slug = params.property_type_slug.lower()
            type_result = await self.db.execute(
                select(PropertyType.id).where(PropertyType.slug == slug)
            )
            type_id = type_result.scalar_one_or_none()
            if type_id:
                type_id_str = str(type_id)
                query = query.where(
                    or_(
                        Property.property_type_id == type_id,
                        Property.property_type_ids.contains([type_id_str]),
                    )
                )
        usd_price = _filterable_usd_price()
        if params.min_price is not None:
            query = query.where(usd_price.is_not(None), usd_price >= params.min_price)
        if params.max_price is not None:
            query = query.where(usd_price.is_not(None), usd_price <= params.max_price)
        if params.bedrooms is not None:
            query = query.where(Property.bedrooms >= params.bedrooms)
        if params.bathrooms is not None:
            query = query.where(Property.bathrooms >= params.bathrooms)
        if params.is_featured is not None:
            query = query.where(Property.is_featured == params.is_featured)
        if params.is_furnished is not None:
            query = query.where(Property.is_furnished == params.is_furnished)
        if params.has_pool is not None:
            query = query.where(Property.has_pool == params.has_pool)
        if params.amenity_ids:
            for aid in params.amenity_ids:
                query = query.where(Property.amenities.any(Amenity.id == aid))
        if params.amenity_slugs:
            for slug in params.amenity_slugs:
                query = query.where(Property.amenities.any(Amenity.slug == slug.lower()))

        sort_col = getattr(Property, params.sort_by, Property.created_at)
        query = query.order_by(sort_col.desc() if params.sort_order == "desc" else sort_col.asc())

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0

        offset = (params.page - 1) * params.page_size
        result = await self.db.execute(query.offset(offset).limit(params.page_size))
        items = [self._to_list_item(p) for p in result.scalars().all()]

        return PaginatedResponse(
            items=items,
            total=total,
            page=params.page,
            page_size=params.page_size,
            pages=ceil(total / params.page_size) if params.page_size else 0,
        )

    async def get_by_slug(
        self,
        slug: str,
        track_view: bool = True,
        published_only: bool = False,
        allow_soft_unavailable: bool = False,
    ) -> Optional[PropertyDetail]:
        normalized = slug.strip().lower()
        query = self._detail_query().where(Property.slug == normalized)
        if published_only:
            query = query.where(Property.status == PropertyStatusEnum.PUBLISHED)
        elif allow_soft_unavailable:
            query = query.where(
                Property.status.in_(
                    [
                        PropertyStatusEnum.PUBLISHED,
                        PropertyStatusEnum.RENTED,
                        PropertyStatusEnum.SOLD,
                        PropertyStatusEnum.ARCHIVED,
                    ]
                )
            )
        result = await self.db.execute(query)
        prop = result.scalar_one_or_none()
        if not prop:
            return None
        if prop.status == PropertyStatusEnum.DRAFT:
            return None
        if track_view and prop.status == PropertyStatusEnum.PUBLISHED:
            await self.increment_views(prop.id)
        return self._to_detail(prop)

    async def increment_views(self, property_id: UUID) -> None:
        # updated_at feeds sitemap lastmod and schema dateModified; a view is not a content change.
        await self.db.execute(
            update(Property)
            .where(Property.id == property_id)
            .values(views_count=func.coalesce(Property.views_count, 0) + 1, updated_at=Property.updated_at)
            .execution_options(synchronize_session=False)
        )

    async def get_by_id(self, property_id: UUID) -> Optional[Property]:
        result = await self.db.execute(self._detail_query().where(Property.id == property_id))
        return result.scalar_one_or_none()

    async def get_featured(self, limit: int = 6, listing_type: Optional[str] = None) -> Sequence[PropertyListItem]:
        query = (
            self._base_query()
            .where(Property.status == PropertyStatusEnum.PUBLISHED, Property.is_featured == True)
            .order_by(Property.created_at.desc())
            .limit(limit)
        )
        if listing_type:
            from app.models import ListingType
            query = query.where(Property.listing_type == ListingType(listing_type))
        result = await self.db.execute(query)
        return [self._to_list_item(p) for p in result.scalars().all()]

    async def get_featured_furnished(self, limit: int = 6) -> Sequence[PropertyListItem]:
        from app.models import ListingType

        query = (
            self._base_query()
            .where(
                Property.status == PropertyStatusEnum.PUBLISHED,
                Property.is_featured == True,
                or_(
                    Property.listing_type == ListingType.FURNISHED,
                    Property.is_furnished == True,
                ),
            )
            .order_by(Property.created_at.desc())
            .limit(limit)
        )
        result = await self.db.execute(query)
        return [self._to_list_item(p) for p in result.scalars().all()]

    async def get_featured_for_sale(self, limit: int = 6) -> Sequence[PropertyListItem]:
        """Featured published listings marked for sale (houses, plots, etc.)."""
        from app.models import ListingType

        query = (
            self._base_query()
            .where(
                Property.status == PropertyStatusEnum.PUBLISHED,
                Property.is_featured == True,
                Property.listing_type == ListingType.SALE,
            )
            .order_by(Property.created_at.desc())
            .limit(limit)
        )
        result = await self.db.execute(query)
        return [self._to_list_item(p) for p in result.scalars().all()]

    # Backward-compatible alias used by older call sites / migrations docs
    async def get_featured_plots(self, limit: int = 6) -> Sequence[PropertyListItem]:
        return await self.get_featured_for_sale(limit=limit)

    async def get_related(
        self, prop: Property, page: int = 1, page_size: int = 12
    ) -> PaginatedResponse[PropertyListItem]:
        """All published listings (rent + sale) except the current property."""
        query = (
            self._base_query()
            .where(
                Property.status == PropertyStatusEnum.PUBLISHED,
                Property.id != prop.id,
            )
            .order_by(Property.created_at.desc())
        )

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0

        offset = (page - 1) * page_size
        result = await self.db.execute(query.offset(offset).limit(page_size))
        items = [self._to_list_item(p) for p in result.scalars().all()]

        return PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            pages=ceil(total / page_size) if page_size else 0,
        )
