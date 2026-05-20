from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.novel_rule_engine import build_default_novel_config, enrich_outline_with_chapter_card  # noqa: E402
from app.services.outline_chapter_sanitize import sanitize_chapter_outline  # noqa: E402


class OutlineChapterCardTest(unittest.TestCase):
    def test_sanitize_keeps_card_fields(self) -> None:
        clean = sanitize_chapter_outline(
            {
                "title": "查账",
                "core_events": ["女主发现账本异常"],
                "conflict": "账房拒不承认",
                "gain": "确认亏空",
                "hook": "发现赵景川签字",
                "forbidden": ["长篇景物描写"],
                "rule_tags": ["twist_due"],
            },
            ["女主"],
            "女主",
        )

        self.assertEqual(clean["conflict"], "账房拒不承认")
        self.assertEqual(clean["gain"], "确认亏空")
        self.assertEqual(clean["hook"], "发现赵景川签字")
        self.assertIn("twist_due", clean["rule_tags"])

    def test_enrich_adds_nested_chapter_card(self) -> None:
        book = SimpleNamespace(title="书", genre="女频宅斗", logline="", metadata_={})
        chapter = SimpleNamespace(order_index=3, title="第三章", outline_snapshot={})
        config = build_default_novel_config(book)

        enriched = enrich_outline_with_chapter_card(
            book,
            chapter,
            {"core_events": ["女主查账"], "shuangdian_type": "打脸"},
            config=config,
        )

        self.assertIn("chapter_card", enriched)
        self.assertIn("twist_due", enriched["rule_tags"])
        self.assertEqual(enriched["chapter_card"]["core_event"], "女主查账")


if __name__ == "__main__":
    unittest.main()
