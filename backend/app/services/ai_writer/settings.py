"""Load / save the editable `ai_writer` settings group from the DB."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Setting
from app.services.ai_writer.contracts import AiWriterSettingsPayload
from app.services.ai_writer.validator import AiWriterSiteSettings

SETTINGS_KEY = "ai_writer"

DEFAULTS = AiWriterSettingsPayload()


def _merge(raw: dict[str, Any] | None) -> AiWriterSettingsPayload:
    data = DEFAULTS.model_dump()
    if raw:
        for k, v in raw.items():
            if k in data and v is not None and v != "":
                data[k] = v
    return AiWriterSettingsPayload.model_validate(data)


async def load_ai_writer_settings(db: AsyncSession) -> AiWriterSettingsPayload:
    result = await db.execute(select(Setting).where(Setting.key == SETTINGS_KEY))
    row = result.scalar_one_or_none()
    value = row.value if row and isinstance(row.value, dict) else None
    return _merge(value)


async def save_ai_writer_settings(
    db: AsyncSession, payload: AiWriterSettingsPayload
) -> AiWriterSettingsPayload:
    result = await db.execute(select(Setting).where(Setting.key == SETTINGS_KEY))
    row = result.scalar_one_or_none()
    value = payload.model_dump()
    if row:
        row.value = value
    else:
        db.add(Setting(key=SETTINGS_KEY, value=value, group="ai_writer"))
    await db.flush()
    return payload


def to_site_settings(payload: AiWriterSettingsPayload) -> AiWriterSiteSettings:
    return AiWriterSiteSettings(
        contact_name=payload.contact_name,
        phone=payload.phone,
        email=payload.email,
        website=payload.website,
        closing_line=payload.closing_line,
    )
