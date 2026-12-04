"""Allocate unique listing codes: [month initial][day][letter], max 4 chars.

Month initials repeat (J = Jan/Jun/Jul). Always pick the next free letter from the DB.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Property
from app.services.ai_writer.validator import validate_listing_code

MONTH_INITIAL = {
    1: "J",
    2: "F",
    3: "M",
    4: "A",
    5: "M",
    6: "J",
    7: "J",
    8: "A",
    9: "S",
    10: "O",
    11: "N",
    12: "D",
}


def _prefix_for(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    return f"{MONTH_INITIAL[dt.month]}{dt.day}"


async def allocate_listing_code(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    exclude_property_id=None,
) -> str:
    """Return the next free code for today, e.g. S22A, S22B, … then S22AA if needed (still ≤4)."""
    prefix = _prefix_for(now)
    result = await db.execute(select(Property.listing_code).where(Property.listing_code.is_not(None)))
    used = {row[0].upper() for row in result.all() if row[0]}

    # Single trailing letter first (fits max 4 when day is 1–9 or 10–31)
    for i in range(26):
        letter = chr(ord("A") + i)
        candidate = f"{prefix}{letter}"
        if len(candidate) <= 4 and validate_listing_code(candidate) and candidate.upper() not in used:
            return candidate

    # Two trailing letters when single letters are exhausted (only if still ≤4 chars)
    for i in range(26):
        for j in range(26):
            letters = f"{chr(ord('A') + i)}{chr(ord('A') + j)}"
            candidate = f"{prefix}{letters}"
            if len(candidate) <= 4 and validate_listing_code(candidate) and candidate.upper() not in used:
                return candidate

    raise RuntimeError(f"No free listing_code left for prefix {prefix}")
