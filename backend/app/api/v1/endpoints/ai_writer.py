"""AI Writing Assistant admin API.

Free testing: set GEMINI_API_KEY (Google AI Studio). Optional: GROQ_API_KEY or ANTHROPIC_API_KEY.
Everything else uses the existing DB and public sitemaps — no extra services.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_admin, require_staff
from app.database.session import get_db
from app.models import AiWriterGeneration, User
from app.services.ai_writer.llm_client import LLMError, ai_writer_configured, provider_status
from app.services.ai_writer.contracts import (
    AiWriterContextRequest,
    AiWriterContextResponse,
    AiWriterExtractRequest,
    AiWriterExtractResponse,
    AiWriterGenerateRequest,
    AiWriterGenerateResponse,
    AiWriterHistoryItem,
    AiWriterSettingsPayload,
    AiWriterTitlesRequest,
    AiWriterTitlesResponse,
    LinkAuditResponse,
)
from app.services.ai_writer.extract import extract_facts
from app.services.ai_writer.generate import generate_listing, generate_titles
from app.services.ai_writer.link_audit import audit_published_internal_links
from app.services.ai_writer.retrieval import build_retrieval_context
from app.services.ai_writer.settings import load_ai_writer_settings, save_ai_writer_settings

router = APIRouter(prefix="/admin/ai-writer", tags=["AI Writer"])


def _http_from_runtime(exc: Exception) -> HTTPException:
    msg = str(exc) or "AI writer failed"
    missing = any(
        x in msg
        for x in ("GEMINI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "No AI key")
    )
    if isinstance(exc, LLMError) or missing:
        code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if not ai_writer_configured() or missing
            else status.HTTP_502_BAD_GATEWAY
        )
        return HTTPException(status_code=code, detail=msg)
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=msg)


@router.get("/status")
async def ai_writer_status(user: Annotated[User, Depends(require_staff)]):
    _ = user
    status_payload = provider_status()
    # Keep anthropic_configured for older UI builds
    status_payload["anthropic_configured"] = status_payload["configured"]
    return status_payload


@router.post("/context", response_model=AiWriterContextResponse)
async def get_writer_context(
    body: AiWriterContextRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    _ = user
    retrieval = await build_retrieval_context(db, body.form)
    return AiWriterContextResponse(retrieval=retrieval)


@router.post("/extract", response_model=AiWriterExtractResponse)
async def extract_listing_facts(
    body: AiWriterExtractRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    """Step 1: fact sheet + conflicts. Rule-based — no Anthropic call."""
    from uuid import uuid4

    from app.models import AiWriterGeneration

    settings_payload = await load_ai_writer_settings(db)
    result = extract_facts(
        body.form,
        confirmations=body.confirmations,
        usd_to_rwf=float(settings_payload.usd_to_rwf_rate),
    )
    db.add(
        AiWriterGeneration(
            id=uuid4(),
            property_id=body.form.property_id,
            created_by=user.id,
            step="extract",
            style_tag=None,
            inputs={"form": body.form.model_dump(mode="json"), "confirmations": body.confirmations},
            outputs=result.model_dump(mode="json"),
            offered_links=None,
        )
    )
    await db.commit()
    return result


@router.post("/titles", response_model=AiWriterTitlesResponse)
async def generate_listing_titles(
    body: AiWriterTitlesRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    try:
        return await generate_titles(
            db,
            form=body.form,
            facts=body.facts,
            user_id=user.id,
            style_tag=str(body.style_tag) if body.style_tag else None,
        )
    except Exception as exc:  # noqa: BLE001
        raise _http_from_runtime(exc) from exc


@router.post("/generate", response_model=AiWriterGenerateResponse)
async def generate_listing_copy(
    body: AiWriterGenerateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
):
    try:
        return await generate_listing(
            db,
            form=body.form,
            facts=body.facts,
            chosen_title=body.chosen_title,
            user_id=user.id,
            title_format=body.title_format,
            style_tag=str(body.style_tag) if body.style_tag else None,
            previous_output=body.previous_output,
            previous_style_tag=body.previous_style_tag,
            append_id_to_card_title=body.append_id_to_card_title,
            regenerate_sections=list(body.regenerate_sections or []),
        )
    except Exception as exc:  # noqa: BLE001
        raise _http_from_runtime(exc) from exc


@router.get("/settings", response_model=AiWriterSettingsPayload)
async def get_ai_writer_settings(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_admin)],
):
    _ = user
    return await load_ai_writer_settings(db)


@router.put("/settings", response_model=AiWriterSettingsPayload)
async def put_ai_writer_settings(
    body: AiWriterSettingsPayload,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_admin)],
):
    _ = user
    if body.usd_to_rwf_rate <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="usd_to_rwf_rate must be > 0")
    saved = await save_ai_writer_settings(db, body)
    await db.commit()
    return saved


@router.get("/history", response_model=list[AiWriterHistoryItem])
async def list_ai_writer_history(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_staff)],
    property_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    all_users: bool = Query(False, description="Admin only: include every user's runs"),
):
    role = user.role.name if user.role else ""
    is_admin = role in {"admin", "super_admin"}

    q = select(AiWriterGeneration).order_by(AiWriterGeneration.created_at.desc()).limit(limit)
    if property_id:
        q = q.where(AiWriterGeneration.property_id == property_id)
    if all_users:
        if not is_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    else:
        q = q.where(AiWriterGeneration.created_by == user.id)

    result = await db.execute(q)
    rows = result.scalars().all()
    return [
        AiWriterHistoryItem(
            id=r.id,
            property_id=r.property_id,
            created_by=r.created_by,
            step=r.step,
            style_tag=r.style_tag,
            created_at=r.created_at,
            model_name=r.model_name,
            tokens_in=r.tokens_in,
            tokens_out=r.tokens_out,
            cost_usd=r.cost_usd,
        )
        for r in rows
    ]


@router.post("/link-audit", response_model=LinkAuditResponse)
async def run_link_audit(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_admin)],
):
    _ = user
    return await audit_published_internal_links(db)
