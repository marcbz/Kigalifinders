"""Rule-based fact extraction and conflict detection.

No external API required. Treats raw notes as data only (prompt-injection safe).
"""

from __future__ import annotations

import re
from typing import Any, Optional

from app.services.ai_writer.contracts import AiWriterExtractResponse, AiWriterFormSnapshot
from app.services.ai_writer.schema import AiWriterConflict, AiWriterFactSheet

FURNISHED_YES_RE = re.compile(
    r"\b(fully\s+)?furnished\b|\bfurniture\s+included\b",
    re.IGNORECASE,
)
FURNISHED_NO_RE = re.compile(r"\bunfurnished\b|\bno\s+furniture\b", re.IGNORECASE)

# Price like 900k, 900,000 RWF, $900, 900 USD
PRICE_RE = re.compile(
    r"(?P<sym>\$)?\s*(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<suffix>[kKmM])?"
    r"(?:\s*(?P<cur>USD|RWF|rwf|usd|\$))?",
    re.IGNORECASE,
)
BATH_FRAC_RE = re.compile(r"\b(?P<n>\d+\.\d+)\s*bath", re.IGNORECASE)
POOL_TABLE_RE = re.compile(r"\bpool\s+table\b|\bbilliards?\b|\bsnooker\b", re.IGNORECASE)
SWIMMING_POOL_RE = re.compile(r"\bswimming\s+pool\b", re.IGNORECASE)
JACUZZI_RE = re.compile(r"\bjacuzzi\b|\bhot\s+tub\b", re.IGNORECASE)
GARDEN_RE = re.compile(r"\bgarden\b|\byard\b", re.IGNORECASE)
PARKING_RE = re.compile(r"\bparking\b|\bcarport\b|\bgarage\b", re.IGNORECASE)
BALCONY_RE = re.compile(r"\bbalcony\b|\bterrace\b", re.IGNORECASE)
KITCHEN_RE = re.compile(r"\bkitchen\b", re.IGNORECASE)
PETS_YES_RE = re.compile(r"\bpets?\s+allowed\b|\bpets?\s+welcome\b|\bpets?\s+ok\b", re.IGNORECASE)
PETS_NO_RE = re.compile(r"\bno\s+pets?\b|\bpets?\s+not\s+allowed\b", re.IGNORECASE)
YEAR_BUILT_RE = re.compile(
    r"\b(?:built|year\s+built|construction)\s*(?:in\s*)?(?P<y>19\d{2}|20\d{2})\b",
    re.IGNORECASE,
)
PLOT_AREA_RE = re.compile(
    r"\b(?:plot|lot|land)\s*(?:area|size)?\s*[:=]?\s*(?P<n>\d{2,5}(?:\.\d+)?)\s*(?:m2|m²|sqm|sq\.?\s*m)\b",
    re.IGNORECASE,
)
LIVING_AREA_RE = re.compile(
    r"\b(?:living|internal|floor|house|apartment)?\s*(?:area|size)\s*[:=]?\s*(?P<n>\d{2,5}(?:\.\d+)?)\s*(?:m2|m²|sqm|sq\.?\s*m)\b",
    re.IGNORECASE,
)
AI_CHATTER_STRIP_RE = re.compile(
    r"here is a polished version.*$|\[current exchange rate\]|as an ai[,:].*$",
    re.IGNORECASE | re.MULTILINE,
)


def _bool_from_notes(notes: str, yes_re: re.Pattern[str], no_re: Optional[re.Pattern[str]] = None) -> Optional[bool]:
    if yes_re.search(notes):
        if no_re and no_re.search(notes):
            return None
        return True
    if no_re and no_re.search(notes):
        return False
    return None


def _clean_notes(raw: Optional[str]) -> str:
    text = (raw or "").strip()
    text = AI_CHATTER_STRIP_RE.sub("", text)
    return text


def _parse_notes_price(notes: str) -> tuple[Optional[float], Optional[str]]:
    """Best-effort price + currency from notes. Returns (amount, currency)."""
    best: Optional[tuple[float, str, int]] = None  # amount, cur, span
    for m in PRICE_RE.finditer(notes):
        num_raw = m.group("num").replace(",", "")
        try:
            amount = float(num_raw)
        except ValueError:
            continue
        suffix = (m.group("suffix") or "").lower()
        if suffix == "k":
            amount *= 1000
        elif suffix == "m":
            amount *= 1_000_000
        cur = (m.group("cur") or "").upper().replace("$", "USD")
        if m.group("sym"):
            cur = "USD"
        if not cur:
            # Heuristic: large round numbers without $ often RWF in Kigali ads
            cur = "RWF" if amount >= 50_000 else "USD"
        span = m.end() - m.start()
        if best is None or span >= best[2]:
            best = (amount, cur, span)
    if not best:
        return None, None
    return best[0], best[1]


def extract_facts(
    form: AiWriterFormSnapshot,
    *,
    confirmations: Optional[dict[str, Any]] = None,
    usd_to_rwf: float = 1450.0,
) -> AiWriterExtractResponse:
    confirmations = confirmations or {}
    notes = _clean_notes(form.raw_notes)
    conflicts: list[AiWriterConflict] = []
    missing: list[str] = []
    assumptions: list[str] = []

    furnished = form.furnished
    notes_furnished: Optional[bool] = None
    if FURNISHED_YES_RE.search(notes) and not FURNISHED_NO_RE.search(notes):
        notes_furnished = True
    elif FURNISHED_NO_RE.search(notes):
        notes_furnished = False

    if (
        furnished is not None
        and notes_furnished is not None
        and furnished != notes_furnished
        and "furnished" not in confirmations
    ):
        conflicts.append(
            AiWriterConflict(
                field="furnished",
                form_value="Yes" if furnished else "No",
                notes_value="furnished" if notes_furnished else "unfurnished",
                message='Form says Furnished={form} but raw notes say "{notes}". Confirm which is correct.'.format(
                    form="Yes" if furnished else "No",
                    notes="furnished" if notes_furnished else "unfurnished",
                ),
            )
        )
    elif "furnished" in confirmations:
        furnished = bool(confirmations["furnished"])
        assumptions.append(f"Furnished set from your confirmation: {furnished}")
    elif furnished is None and notes_furnished is not None:
        furnished = notes_furnished
        assumptions.append(f"Furnished inferred from notes: {furnished}")

    # Bathrooms
    bathrooms = form.bathrooms
    bath_m = BATH_FRAC_RE.search(notes)
    if bath_m and "bathrooms" not in confirmations:
        conflicts.append(
            AiWriterConflict(
                field="bathrooms",
                form_value=str(form.bathrooms) if form.bathrooms is not None else None,
                notes_value=bath_m.group("n"),
                message=(
                    f"Raw notes mention {bath_m.group('n')} bathrooms. "
                    "Only whole numbers are allowed. Confirm 2 or 3 (or another whole number)."
                ),
            )
        )
    elif "bathrooms" in confirmations:
        bathrooms = int(confirmations["bathrooms"])
        assumptions.append(f"Bathrooms set from your confirmation: {bathrooms}")

    # Pool vs pool table
    pool = form.pool
    if POOL_TABLE_RE.search(notes) and not SWIMMING_POOL_RE.search(notes):
        if pool is True and "pool" not in confirmations:
            conflicts.append(
                AiWriterConflict(
                    field="pool",
                    form_value="Yes",
                    notes_value="pool table / billiards",
                    message=(
                        'Notes mention a pool table/billiards, not a swimming pool. '
                        'Pool should stay No unless there is a swimming pool.'
                    ),
                )
            )
        elif pool is not False:
            pool = False
            assumptions.append("Pool set to No (notes mention pool table/billiards only)")
    if "pool" in confirmations:
        pool = bool(confirmations["pool"])

    # Price / currency mismatch
    price = form.price
    currency = (form.currency or "USD").upper()
    notes_price, notes_cur = _parse_notes_price(notes)
    if (
        price is not None
        and notes_price is not None
        and notes_cur
        and "price" not in confirmations
    ):
        form_cur = currency
        # Flag when magnitudes disagree wildly or currencies disagree with similar digit strings
        if notes_cur != form_cur:
            # e.g. form 900000 USD vs notes 900k (RWF)
            conflicts.append(
                AiWriterConflict(
                    field="price",
                    form_value=f"{price:g} {form_cur}",
                    notes_value=f"{notes_price:g} {notes_cur}",
                    message=(
                        f"Form price is {price:g} {form_cur} but notes look like "
                        f"{notes_price:g} {notes_cur}. Confirm the correct amount and currency."
                    ),
                )
            )
        elif form_cur == "USD" and notes_cur == "USD":
            # Same currency but order-of-magnitude gap (900 vs 900000)
            ratio = max(price, notes_price) / max(min(price, notes_price), 1)
            if ratio >= 50:
                conflicts.append(
                    AiWriterConflict(
                        field="price",
                        form_value=f"{price:g} {form_cur}",
                        notes_value=f"{notes_price:g} {notes_cur}",
                        message=(
                            f"Form price ({price:g} {form_cur}) and notes ({notes_price:g}) "
                            "differ a lot. Confirm which is correct."
                        ),
                    )
                )
    if "price" in confirmations:
        price = float(confirmations["price"])
        if "currency" in confirmations:
            currency = str(confirmations["currency"]).upper()
        assumptions.append(f"Price set from your confirmation: {price:g} {currency}")

    # Only show RWF in copy when the working currency is/was RWF (never invent RWF for USD).
    source_was_rwf = currency == "RWF"

    if currency == "RWF" and price is not None and usd_to_rwf > 0:
        usd = round(price / usd_to_rwf)
        # Round to a clean number
        if usd >= 100:
            usd = int(round(usd / 10) * 10)
        assumptions.append(
            f"Converted {price:g} RWF to about ${usd} using fixed rate 1 USD = {usd_to_rwf:g} RWF"
        )
        price = float(usd)
        currency = "USD"
        source_was_rwf = True

    for label, value in (
        ("neighborhood", form.neighborhood),
        ("property_type", form.property_type),
        ("bedrooms", form.bedrooms),
        ("price", price),
    ):
        if value is None or value == "":
            missing.append(label)

    # Infer amenity / size fields from notes when the form left them blank
    def _fill_bool(current: Optional[bool], inferred: Optional[bool], label: str) -> Optional[bool]:
        if current is not None:
            return current
        if inferred is not None:
            assumptions.append(f"{label} inferred from notes: {inferred}")
            return inferred
        return None

    jacuzzi = _fill_bool(form.jacuzzi, _bool_from_notes(notes, JACUZZI_RE), "Jacuzzi")
    garden = _fill_bool(form.garden, _bool_from_notes(notes, GARDEN_RE), "Garden")
    parking = _fill_bool(form.parking, _bool_from_notes(notes, PARKING_RE), "Parking")
    balcony = _fill_bool(form.balcony, _bool_from_notes(notes, BALCONY_RE), "Balcony")
    kitchen = _fill_bool(form.kitchen, _bool_from_notes(notes, KITCHEN_RE), "Kitchen")
    pets_allowed = _fill_bool(
        form.pets_allowed,
        _bool_from_notes(notes, PETS_YES_RE, PETS_NO_RE),
        "Pets allowed",
    )
    if pool is None:
        if SWIMMING_POOL_RE.search(notes):
            pool = True
            assumptions.append("Pool inferred from notes: True")
        elif not POOL_TABLE_RE.search(notes):
            pool = False

    year_built = form.year_built
    if year_built is None:
        ym = YEAR_BUILT_RE.search(notes)
        if ym:
            year_built = int(ym.group("y"))
            assumptions.append(f"Year built inferred from notes: {year_built}")

    plot_area_sqm = form.plot_area_sqm
    if plot_area_sqm is None:
        pm = PLOT_AREA_RE.search(notes)
        if pm:
            plot_area_sqm = float(pm.group("n"))
            assumptions.append(f"Plot area inferred from notes: {plot_area_sqm:g} m²")

    living_area_sqm = form.living_area_sqm
    if living_area_sqm is None:
        lm = LIVING_AREA_RE.search(notes)
        if lm:
            living_area_sqm = float(lm.group("n"))
            assumptions.append(f"Living area inferred from notes: {living_area_sqm:g} m²")

    extras: list[str] = []
    if form.landmark:
        extras.append(f"landmark:{form.landmark}")
    if POOL_TABLE_RE.search(notes):
        extras.append("billiards table")

    facts = AiWriterFactSheet(
        listing_type=form.listing_type or "rent",
        property_type=form.property_type,
        district=form.district,
        neighborhood=form.neighborhood,
        bedrooms=form.bedrooms,
        bathrooms=bathrooms,
        price=price,
        currency=currency,
        price_period=form.price_period or "month",
        furnished=furnished,
        pool=pool if pool is not None else False,
        jacuzzi=jacuzzi,
        garden=garden,
        parking=parking,
        balcony=balcony,
        kitchen=kitchen,
        pets_allowed=pets_allowed,
        year_built=year_built,
        plot_area_sqm=plot_area_sqm,
        living_area_sqm=living_area_sqm,
        landmark=form.landmark,
        listing_code=form.listing_code,
        source_was_rwf=source_was_rwf,
        extras=extras,
        raw_notes_summary=(notes[:500] if notes else None),
    )

    return AiWriterExtractResponse(
        facts=facts,
        conflicts=conflicts,
        missing=missing,
        assumptions=assumptions,
        needs_confirmation=bool(conflicts),
    )
