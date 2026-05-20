from __future__ import annotations

from app.models import Chapter, Volume
from app.services.outline_digest import (
    format_compact_outline_digest as _format_compact_outline_digest,
)


def format_compact_outline_digest(
    chapters: list[Chapter],
    volumes: list[Volume],
    *,
    max_chapters: int | None = None,
) -> str:
    return _format_compact_outline_digest(
        chapters,
        volumes,
        max_chapters=max_chapters,
    )
