from __future__ import annotations

from typing import Any

from app.services.outline_chapter_sanitize import sanitize_chapter_outline as _sanitize_chapter_outline
from app.services.outline_generate import (
    MAX_CHAPTER_COUNT,
    MIN_CHAPTER_COUNT,
    generate_arc_chapter_defs,
)


def sanitize_chapter_outline(
    chapter_data: dict[str, Any],
    names: list[str],
    protagonist: str,
) -> dict[str, Any]:
    """Compatibility adapter for legacy outline chapter cleanup."""
    return _sanitize_chapter_outline(chapter_data, names, protagonist)


__all__ = [
    "MAX_CHAPTER_COUNT",
    "MIN_CHAPTER_COUNT",
    "generate_arc_chapter_defs",
    "sanitize_chapter_outline",
]
