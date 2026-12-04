"""One-time admin tool: scan published listing descriptions for internal links that 404."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ai_writer.contracts import BrokenLinkHit, LinkAuditResponse
from app.services.ai_writer.retrieval import (
    extract_internal_urls_from_html_or_markdown,
    load_published_properties,
)
from app.services.indexnow import site_url

logger = logging.getLogger(__name__)


async def _check_url(client: httpx.AsyncClient, path_or_url: str) -> tuple[str, int | None, str | None]:
    url = path_or_url if path_or_url.startswith("http") else site_url(path_or_url)
    try:
        resp = await client.head(url)
        if resp.status_code in (405, 501):
            resp = await client.get(url)
        code = resp.status_code
        if code >= 400:
            return url, code, f"HTTP {code}"
        return url, code, None
    except Exception as exc:  # noqa: BLE001
        return url, None, str(exc)


async def audit_published_internal_links(
    db: AsyncSession,
    *,
    concurrency: int = 8,
    max_links: int = 2000,
) -> LinkAuditResponse:
    props = await load_published_properties(db)
    url_to_props: dict[str, list] = {}
    for prop in props:
        for u in extract_internal_urls_from_html_or_markdown(prop.description or ""):
            url_to_props.setdefault(u, []).append(prop)

    unique_urls = list(url_to_props.keys())[:max_links]
    results: dict[str, tuple[str, int | None, str | None]] = {}
    sem = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:

        async def _run(path: str) -> None:
            async with sem:
                results[path] = await _check_url(client, path)

        await asyncio.gather(*[_run(u) for u in unique_urls])

    broken: list[BrokenLinkHit] = []
    for path, (abs_u, code, err) in results.items():
        is_broken = code == 404 or code is None
        if not is_broken:
            continue
        for prop in url_to_props.get(path, []):
            broken.append(
                BrokenLinkHit(
                    property_id=prop.id,
                    property_slug=prop.slug,
                    property_title=prop.title,
                    url=abs_u,
                    status_code=code,
                    error=err if code != 404 else None,
                )
            )

    logger.info(
        "ai_writer link audit: scanned=%s links=%s broken=%s",
        len(props),
        len(unique_urls),
        len(broken),
    )
    return LinkAuditResponse(
        scanned_properties=len(props),
        links_checked=len(unique_urls),
        broken=broken,
        checked_at=datetime.now(timezone.utc),
    )
