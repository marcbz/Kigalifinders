"""Minimal Anthropic Messages API client via httpx (no extra SDK package)."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


@dataclass
class ClaudeUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""

    @property
    def cost_usd_estimate(self) -> float:
        # Rough Sonnet-class estimate; logged for ops, not billing-grade.
        return (self.input_tokens * 3e-6) + (self.output_tokens * 15e-6)


class AnthropicError(RuntimeError):
    pass


def anthropic_configured() -> bool:
    return bool(settings.ANTHROPIC_API_KEY and settings.ANTHROPIC_API_KEY.strip())


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise AnthropicError("Empty model response")
    m = JSON_BLOCK_RE.search(text)
    raw = m.group(1).strip() if m else text
    # If the model returned leading prose, snip from first { to last }
    if not raw.startswith("{"):
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            raw = raw[start : end + 1]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AnthropicError(f"Model did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AnthropicError("Model JSON root must be an object")
    return data


async def claude_json(
    *,
    system: str,
    user: str,
    max_tokens: int = 4096,
) -> tuple[dict[str, Any], ClaudeUsage]:
    if not anthropic_configured():
        raise AnthropicError(
            "ANTHROPIC_API_KEY is not set. Add it to the backend .env to use Write with AI."
        )

    model = settings.AI_WRITER_MODEL or "claude-sonnet-5-5"
    timeout = float(settings.AI_WRITER_TIMEOUT_SECONDS or 90)
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "x-api-key": settings.ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(ANTHROPIC_URL, headers=headers, json=payload)
        if resp.status_code >= 400:
            logger.error("Anthropic error %s: %s", resp.status_code, resp.text[:500])
            raise AnthropicError(f"Anthropic API error {resp.status_code}")
        body = resp.json()

    usage_raw = body.get("usage") or {}
    usage = ClaudeUsage(
        input_tokens=int(usage_raw.get("input_tokens") or 0),
        output_tokens=int(usage_raw.get("output_tokens") or 0),
        model=model,
    )
    parts = []
    for block in body.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text") or "")
    text = "\n".join(parts)
    logger.info(
        "ai_writer claude tokens_in=%s tokens_out=%s cost~=%.4f model=%s",
        usage.input_tokens,
        usage.output_tokens,
        usage.cost_usd_estimate,
        model,
    )
    return _extract_json(text), usage
