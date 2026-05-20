"""Chapter outline cleaning helpers."""

from __future__ import annotations

from app.services.character_roster import sanitize_outline_events


def sanitize_chapter_outline(
    chapter_data: dict,
    names: list[str],
    protagonist: str,
) -> dict:
    title = str(chapter_data.get("title", "")).strip()
    events = chapter_data.get("core_events", [])
    if not isinstance(events, list):
        events = []
    events = sanitize_outline_events(events, names, protagonist)[:6]
    shuang = str(chapter_data.get("shuangdian_type", "")).strip()[:50]
    curve = chapter_data.get("emotion_curve", [])
    if not isinstance(curve, list):
        curve = []
    curve = [str(x).strip() for x in curve if str(x).strip()][:6]
    target_words = chapter_data.get("target_words", 3000)
    try:
        target_words = int(target_words)
    except (TypeError, ValueError):
        target_words = 3000
    target_words = max(1200, min(6000, target_words))
    return {
        "title": title[:80],
        "core_events": events,
        "shuangdian_type": shuang,
        "emotion_curve": curve,
        "target_words": target_words,
    }
