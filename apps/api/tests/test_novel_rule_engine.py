from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.novel_rule_engine import (  # noqa: E402
    build_chapter_card,
    build_default_novel_config,
    format_rule_prompt_block,
    normalize_novel_config,
)


class NovelRuleEngineTest(unittest.TestCase):
    def test_default_config_matches_female_rebirth_house_fight(self) -> None:
        book = SimpleNamespace(
            title="重生后我成了权谋女主",
            genre="女频重生宅斗",
            logline="女主重生复仇，联手失势皇子夺嫡",
            metadata_={},
        )

        config = build_default_novel_config(book)

        self.assertEqual(config.platform, "番茄")
        self.assertEqual(config.pace, "fast")
        self.assertIn("身份压制", config.plot_drive)
        self.assertLessEqual(config.environment_ratio, 0.08)

    def test_chapter_card_uses_outline_and_fallbacks(self) -> None:
        book = SimpleNamespace(title="书", genre="玄幻", logline="少年升级破局", metadata_={})
        chapter = SimpleNamespace(order_index=3, title="第三章", outline_snapshot={})
        config = build_default_novel_config(book)

        card = build_chapter_card(
            book,
            chapter,
            {
                "core_events": ["主角发现账本异常"],
                "shuangdian_type": "打脸",
            },
            config=config,
        )

        self.assertEqual(card.core_event, "主角发现账本异常")
        self.assertEqual(card.shuangdian, "打脸")
        self.assertTrue(card.conflict)
        self.assertIn("twist_due", card.rule_tags)

    def test_prompt_block_contains_required_sections(self) -> None:
        book = SimpleNamespace(title="书", genre="无限流", logline="副本求生", metadata_={})
        chapter = SimpleNamespace(order_index=1, title="第一章", outline_snapshot={})
        config = build_default_novel_config(book)
        card = build_chapter_card(book, chapter, {}, config=config)

        block = format_rule_prompt_block(config, card)

        self.assertIn("Novel Rule Engine", block)
        self.assertIn("Chapter Card", block)
        self.assertIn(card.hook, block)
        self.assertIn("节奏规则", block)

    def test_platform_defaults_are_normalized(self) -> None:
        book = SimpleNamespace(title="书", genre="玄幻", logline="", metadata_={})

        config = normalize_novel_config({"platform": "起点"}, book=book)

        self.assertEqual(config.platform, "起点")
        self.assertEqual(config.pace, "medium")
        self.assertGreaterEqual(config.chapter_words, 3000)


if __name__ == "__main__":
    unittest.main()
