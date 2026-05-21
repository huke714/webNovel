"""Chapter reference sync after save (no diagnosis)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.chapter_reference_sync import ChapterReferenceSyncResult  # noqa: E402


def test_reference_sync_result_message():
    r = ChapterReferenceSyncResult(summary_updated=True, outline_synced=True)
    assert "摘要" in r.message
    assert "大纲" in r.message

    r2 = ChapterReferenceSyncResult(summary_updated=False, outline_synced=False)
    assert r2.message == "已保存"
