"""Light sanitization of model markdown before it reaches the admin form / DB."""

from __future__ import annotations

import re

_SCRIPT_RE = re.compile(r"<script\b[^>]*>[\s\S]*?</script>", re.IGNORECASE)
_IFRAME_RE = re.compile(r"<iframe\b[^>]*>[\s\S]*?</iframe>", re.IGNORECASE)
_ON_EVENT_RE = re.compile(r"\son\w+\s*=\s*([\"']).*?\1", re.IGNORECASE)
_JS_HREF_RE = re.compile(r"\((\s*javascript:[^)]*)\)", re.IGNORECASE)


def sanitize_description_markdown(text: str) -> str:
    if not text:
        return ""
    out = _SCRIPT_RE.sub("", text)
    out = _IFRAME_RE.sub("", out)
    out = _ON_EVENT_RE.sub("", out)
    out = _JS_HREF_RE.sub("(#)", out)
    # Strip null bytes / weird control chars except newlines/tabs
    out = "".join(ch for ch in out if ch in "\n\t\r" or ord(ch) >= 32)
    return out.strip()
