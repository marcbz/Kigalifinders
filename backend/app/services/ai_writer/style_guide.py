"""Load the editable AI writer style guide from the repo."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path


def style_guide_path() -> Path:
    """Repo-root `ai-writer/style-guide.md` (backend/app/services/ai_writer → 4 parents up)."""
    return Path(__file__).resolve().parents[4] / "ai-writer" / "style-guide.md"


@lru_cache(maxsize=1)
def _read_style_guide() -> str:
    path = style_guide_path()
    if not path.is_file():
        raise FileNotFoundError(f"AI writer style guide not found at {path}")
    return path.read_text(encoding="utf-8")


def load_style_guide(*, refresh: bool = False) -> str:
    """Return the full style guide markdown. Raises FileNotFoundError if missing."""
    if refresh:
        _read_style_guide.cache_clear()
    return _read_style_guide()


def load_style_guide_for_prompt(*, refresh: bool = False) -> str:
    """Compact rules for the model — drop long few-shot bodies so Gemini stays fast."""
    full = load_style_guide(refresh=refresh)
    marker = "## Few-shot examples"
    if marker not in full:
        return full
    head, _, rest = full.partition(marker)
    compact_lines: list[str] = [marker, ""]
    in_fence = False
    for line in rest.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        compact_lines.append(line)
    compact = "\n".join(compact_lines).strip()
    return (
        f"{head.rstrip()}\n\n{compact}\n\n"
        "(Full example bodies are on the server in ai-writer/style-guide.md; "
        "imitate their SEO quality, not their exact wording.)\n"
    )
