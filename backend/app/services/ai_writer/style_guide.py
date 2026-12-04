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
    """Return the style guide markdown. Raises FileNotFoundError if missing."""
    if refresh:
        _read_style_guide.cache_clear()
    return _read_style_guide()
