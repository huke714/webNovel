from __future__ import annotations

import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))


class ChapterListLiteTest(unittest.TestCase):
    def test_chapter_out_omit_content_preserves_has_content(self) -> None:
        try:
            from app.routers.chapters import _chapter_out
        except ModuleNotFoundError as exc:
            self.skipTest(f"API dependencies not installed: {exc}")

        chapter = MagicMock()
        chapter.id = uuid.uuid4()
        chapter.book_id = uuid.uuid4()
        chapter.volume_id = None
        chapter.order_index = 1
        chapter.title = "第一章"
        chapter.content = "  正文内容  "
        chapter.outline_snapshot = {}
        chapter.generation_meta = {}
        chapter.status = "draft"
        chapter.summary = ""

        lite = _chapter_out(chapter, omit_content=True)
        full = _chapter_out(chapter, omit_content=False)

        self.assertEqual(lite.content, "")
        self.assertTrue(lite.has_content)
        self.assertEqual(full.content, "  正文内容  ")
        self.assertTrue(full.has_content)

        chapter.content = "   "
        empty = _chapter_out(chapter, omit_content=True)
        self.assertFalse(empty.has_content)


if __name__ == "__main__":
    unittest.main()
