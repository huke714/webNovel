from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.pace_service import PaceService  # noqa: E402
from webnovel_shared.schemas import PaceIssue, PaceMetrics  # noqa: E402


class _Resp:
    content = "女主发现账本异常，拿出旧账质问账房。\n\n账房拒不承认，她当众揭穿漏洞完成打脸。\n\n然而，新秘密出现！"


class _Router:
    async def complete(self, *args, **kwargs):
        return _Resp()


class PaceServiceTest(unittest.TestCase):
    def test_fix_returns_plain_text_from_router(self) -> None:
        service = PaceService(db=SimpleNamespace(), router=_Router())
        book = SimpleNamespace(title="书", genre="女频宅斗", logline="", metadata_={})
        chapter = SimpleNamespace(order_index=1, title="第一章", outline_snapshot={})

        async def load(_book_id, _chapter_id):
            return book, chapter

        service._load_book_chapter = load  # type: ignore[method-assign]

        fixed = asyncio.run(
            service.fix(
                "book-id",  # type: ignore[arg-type]
                "chapter-id",  # type: ignore[arg-type]
                "她想了很久。",
                [PaceIssue(severity="block", category="missing_progress", message="缺少推进")],
                PaceMetrics(word_count=6),
            )
        )

        self.assertIn("发现账本异常", fixed)
        self.assertNotIn("```", fixed)


if __name__ == "__main__":
    unittest.main()
