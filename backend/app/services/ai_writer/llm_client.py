"""AI writer LLM client — Gemini (free), Groq (free), or Anthropic (paid).

Default for testing: Google Gemini free API key from AI Studio.
No extra Python packages — httpx only.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)

Provider = Literal["gemini", "groq", "anthropic"]

# Try these in order when Gemini is busy / a model id is retired.
GEMINI_MODEL_FALLBACKS = (
    "gemini-3.8-flash",
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash-lite",
)


@dataclass
class ModelUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    provider: str = ""

    @property
    def cost_usd_estimate(self) -> float:
        if self.provider == "anthropic":
            return (self.input_tokens * 3e-6) + (self.output_tokens * 15e-6)
        return 0.0  # free-tier providers


# Back-compat alias used by generate.py / history
ClaudeUsage = ModelUsage


class LLMError(RuntimeError):
    pass


# Back-compat
AnthropicError = LLMError


def _gemini_key() -> str:
    return (settings.GEMINI_API_KEY or settings.GOOGLE_AI_API_KEY or "").strip()


def _groq_key() -> str:
    return (settings.GROQ_API_KEY or "").strip()


def _anthropic_key() -> str:
    return (settings.ANTHROPIC_API_KEY or "").strip()


def resolve_provider() -> Provider | None:
    """Pick provider: explicit AI_WRITER_PROVIDER, else first available free→paid."""
    forced = (settings.AI_WRITER_PROVIDER or "auto").strip().lower()
    if forced in ("gemini", "google"):
        return "gemini" if _gemini_key() else None
    if forced == "groq":
        return "groq" if _groq_key() else None
    if forced == "anthropic":
        return "anthropic" if _anthropic_key() else None
    # auto: prefer free Gemini, then Groq, then Anthropic
    if _gemini_key():
        return "gemini"
    if _groq_key():
        return "groq"
    if _anthropic_key():
        return "anthropic"
    return None


def ai_writer_configured() -> bool:
    return resolve_provider() is not None


def anthropic_configured() -> bool:
    """Legacy name — true if any supported provider is configured."""
    return ai_writer_configured()


def provider_status() -> dict[str, Any]:
    p = resolve_provider()
    return {
        "configured": p is not None,
        "provider": p,
        "gemini_configured": bool(_gemini_key()),
        "groq_configured": bool(_groq_key()),
        "anthropic_configured": bool(_anthropic_key()),
    }


def _repair_truncated_json(raw: str) -> str:
    """Best-effort close for truncated model JSON (common when max tokens hit mid-string)."""
    s = raw.rstrip()
    if not s:
        return s
    # Close an open string if we ended mid-value
    in_string = False
    escape = False
    for ch in s:
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
    if in_string:
        s += '"'
    # Drop a trailing dangling comma
    s = re.sub(r",\s*$", "", s)
    # Balance braces / brackets
    opens = s.count("{") - s.count("}")
    open_brackets = s.count("[") - s.count("]")
    if open_brackets > 0:
        s += "]" * open_brackets
    if opens > 0:
        s += "}" * opens
    return s


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise LLMError("Empty model response")
    m = JSON_BLOCK_RE.search(text)
    raw = m.group(1).strip() if m else text
    if not raw.startswith("{"):
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            raw = raw[start : end + 1]
        elif start >= 0:
            raw = raw[start:]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as first_exc:
        repaired = _repair_truncated_json(raw)
        try:
            data = json.loads(repaired)
            logger.warning("Recovered truncated JSON via repair (%s)", first_exc)
        except json.JSONDecodeError as exc:
            raise LLMError(f"Model did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("Model JSON root must be an object")
    return data


def _gemini_models_to_try() -> list[str]:
    preferred = (settings.AI_WRITER_MODEL or "").strip()
    if preferred.startswith("claude") or "llama" in preferred.lower():
        preferred = ""
    if preferred in ("gemini-2.0-flash", "gemini-2.0-flash-001", "gemini-1.5-flash", "gemini-1.5-pro"):
        preferred = ""
    ordered: list[str] = []
    if preferred:
        ordered.append(preferred)
    for m in GEMINI_MODEL_FALLBACKS:
        if m not in ordered:
            ordered.append(m)
    return ordered


async def _gemini_json(*, system: str, user: str, max_tokens: int) -> tuple[dict[str, Any], ModelUsage]:
    key = _gemini_key()
    if not key:
        raise LLMError("GEMINI_API_KEY is not set.")
    timeout = float(settings.AI_WRITER_TIMEOUT_SECONDS or 90)
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }

    last_err = ""
    async with httpx.AsyncClient(timeout=timeout) as client:
        for model in _gemini_models_to_try():
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={key}"
            )
            # Retry transient overload (503 / 429) a few times per model
            for attempt in range(3):
                resp = await client.post(url, json=payload)
                if resp.status_code in (429, 503):
                    last_err = resp.text[:200]
                    wait = 1.5 * (attempt + 1)
                    logger.warning(
                        "Gemini %s busy (%s), retry in %.1fs (attempt %s)",
                        model,
                        resp.status_code,
                        wait,
                        attempt + 1,
                    )
                    await asyncio.sleep(wait)
                    continue
                if resp.status_code == 404:
                    last_err = resp.text[:200]
                    logger.warning("Gemini model unavailable %s — trying next", model)
                    break  # next model
                if resp.status_code >= 400:
                    logger.error("Gemini error %s: %s", resp.status_code, resp.text[:500])
                    raise LLMError(f"Gemini API error {resp.status_code}: {resp.text[:200]}")

                body = resp.json()
                parts: list[str] = []
                finish_reason = None
                for cand in body.get("candidates") or []:
                    finish_reason = cand.get("finishReason") or finish_reason
                    content = cand.get("content") or {}
                    for part in content.get("parts") or []:
                        if isinstance(part.get("text"), str):
                            parts.append(part["text"])
                text = "\n".join(parts)
                if not text.strip():
                    last_err = f"empty response (finishReason={finish_reason})"
                    break
                usage_meta = body.get("usageMetadata") or {}
                usage = ModelUsage(
                    input_tokens=int(usage_meta.get("promptTokenCount") or 0),
                    output_tokens=int(usage_meta.get("candidatesTokenCount") or 0),
                    model=model,
                    provider="gemini",
                )
                try:
                    data = _extract_json(text)
                except LLMError as parse_exc:
                    # Truncated mid-JSON — bump tokens once and retry same model
                    if finish_reason == "MAX_TOKENS" or "Unterminated string" in str(parse_exc):
                        last_err = str(parse_exc)
                        if max_tokens < 8192 and attempt == 0:
                            logger.warning(
                                "Gemini truncated JSON on %s — retrying with more tokens",
                                model,
                            )
                            max_tokens = min(8192, max(max_tokens * 2, 8192))
                            payload["generationConfig"]["maxOutputTokens"] = max_tokens
                            continue
                        raise LLMError(
                            "The AI response was cut off mid-listing (too long for one reply). "
                            "Click Generate again — it usually succeeds on retry."
                        ) from parse_exc
                    raise
                logger.info(
                    "ai_writer gemini tokens_in=%s tokens_out=%s model=%s finish=%s",
                    usage.input_tokens,
                    usage.output_tokens,
                    model,
                    finish_reason,
                )
                return data, usage
            else:
                # exhausted retries for this model on 503/429 — try next model
                continue

    raise LLMError(
        "Gemini is temporarily busy (high demand). Wait ~30 seconds and try again, "
        "or add a free GROQ_API_KEY from https://console.groq.com as a backup. "
        f"Last error: {last_err[:160]}"
    )


async def _groq_json(*, system: str, user: str, max_tokens: int) -> tuple[dict[str, Any], ModelUsage]:
    key = _groq_key()
    if not key:
        raise LLMError("GROQ_API_KEY is not set.")
    model = (settings.AI_WRITER_MODEL or "").strip()
    if not model or model.startswith("claude") or model.startswith("gemini"):
        model = "llama-3.3-70b-versatile"
    timeout = float(settings.AI_WRITER_TIMEOUT_SECONDS or 90)
    payload = {
        "model": model,
        "temperature": 0.7,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers,
            json=payload,
        )
        if resp.status_code >= 400:
            logger.error("Groq error %s: %s", resp.status_code, resp.text[:500])
            raise LLMError(f"Groq API error {resp.status_code}")
        body = resp.json()

    text = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    usage_raw = body.get("usage") or {}
    usage = ModelUsage(
        input_tokens=int(usage_raw.get("prompt_tokens") or 0),
        output_tokens=int(usage_raw.get("completion_tokens") or 0),
        model=model,
        provider="groq",
    )
    logger.info(
        "ai_writer groq tokens_in=%s tokens_out=%s model=%s",
        usage.input_tokens,
        usage.output_tokens,
        model,
    )
    return _extract_json(text), usage


async def _anthropic_json(*, system: str, user: str, max_tokens: int) -> tuple[dict[str, Any], ModelUsage]:
    key = _anthropic_key()
    if not key:
        raise LLMError("ANTHROPIC_API_KEY is not set.")
    model = (settings.AI_WRITER_MODEL or "").strip()
    if not model or model.startswith("gemini") or "llama" in model.lower():
        model = "claude-sonnet-5-5"
    timeout = float(settings.AI_WRITER_TIMEOUT_SECONDS or 90)
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=payload,
        )
        if resp.status_code >= 400:
            logger.error("Anthropic error %s: %s", resp.status_code, resp.text[:500])
            raise LLMError(f"Anthropic API error {resp.status_code}")
        body = resp.json()

    parts = []
    for block in body.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text") or "")
    text = "\n".join(parts)
    usage_raw = body.get("usage") or {}
    usage = ModelUsage(
        input_tokens=int(usage_raw.get("input_tokens") or 0),
        output_tokens=int(usage_raw.get("output_tokens") or 0),
        model=model,
        provider="anthropic",
    )
    logger.info(
        "ai_writer anthropic tokens_in=%s tokens_out=%s cost~=%.4f model=%s",
        usage.input_tokens,
        usage.output_tokens,
        usage.cost_usd_estimate,
        model,
    )
    return _extract_json(text), usage


async def complete_json(
    *,
    system: str,
    user: str,
    max_tokens: int = 4096,
) -> tuple[dict[str, Any], ModelUsage]:
    """Generate JSON from the configured provider (Gemini / Groq / Anthropic).

    If Gemini is overloaded and a Groq key exists, automatically fall back to Groq.
    """
    provider = resolve_provider()
    if provider is None:
        raise LLMError(
            "No AI key configured. For free testing set GEMINI_API_KEY "
            "(https://aistudio.google.com/apikey). Optional: GROQ_API_KEY or ANTHROPIC_API_KEY."
        )
    if provider == "gemini":
        try:
            return await _gemini_json(system=system, user=user, max_tokens=max_tokens)
        except LLMError as exc:
            msg = str(exc).lower()
            busy = "busy" in msg or "503" in msg or "high demand" in msg or "unavailable" in msg
            if busy and _groq_key():
                logger.warning("Gemini failed (%s) — falling back to Groq", exc)
                return await _groq_json(system=system, user=user, max_tokens=max_tokens)
            raise
    if provider == "groq":
        return await _groq_json(system=system, user=user, max_tokens=max_tokens)
    return await _anthropic_json(system=system, user=user, max_tokens=max_tokens)


# Back-compat name used by generate.py
async def claude_json(
    *,
    system: str,
    user: str,
    max_tokens: int = 4096,
) -> tuple[dict[str, Any], ModelUsage]:
    return await complete_json(system=system, user=user, max_tokens=max_tokens)
