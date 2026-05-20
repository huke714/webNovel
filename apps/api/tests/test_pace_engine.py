from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.pace_engine import evaluate_pace, evaluate_pace_with_metrics, has_blocking_issue  # noqa: E402
from webnovel_shared.schemas import ChapterCard, NovelConfig  # noqa: E402


class PaceEngineTest(unittest.TestCase):
    def test_flags_missing_progress_and_conflict(self) -> None:
        config = NovelConfig(novel_type="女频宅斗", conflict_ratio=0.7)
        card = ChapterCard(core_event="发现账本异常", conflict="账房拒不承认", hook="赵景川签字出现")

        issues = evaluate_pace("她心中很乱，想起前世种种。\n\n她又想了许久。", config=config, chapter_card=card)

        categories = {issue.category for issue in issues}
        self.assertIn("missing_progress", categories)
        self.assertIn("missing_conflict", categories)
        self.assertTrue(has_blocking_issue(issues))

    def test_passes_basic_action_conflict_and_hook(self) -> None:
        config = NovelConfig(novel_type="女频宅斗", conflict_ratio=0.7, shuangdian=["打脸"])
        card = ChapterCard(
            core_event="发现账本异常",
            conflict="账房拒不承认",
            shuangdian="打脸",
            hook="赵景川签字出现",
        )
        text = "女主发现账本异常，立刻拿出旧账质问账房。\n\n账房拒不承认，她当众揭穿漏洞完成打脸。\n\n然而，账册末尾竟然出现赵景川的签字！"

        issues = evaluate_pace(text, config=config, chapter_card=card)

        self.assertFalse(has_blocking_issue(issues))
        self.assertNotIn("weak_hook", {issue.category for issue in issues})

    def test_metrics_and_rule_tags_are_reported(self) -> None:
        config = NovelConfig(novel_type="女频宅斗", conflict_ratio=0.7, shuangdian=["打脸"])
        card = ChapterCard(
            core_event="查账",
            conflict="账房阻拦",
            shuangdian="打脸",
            hook="新秘密出现",
            rule_tags=["twist_due", "stage_climax_due"],
        )
        text = "她发现账本异常，拿出旧账质问账房。“你还要装到什么时候？”\n\n账房拒不承认，她当众揭穿漏洞完成打脸。\n\n然而，新秘密出现！"

        issues, metrics = evaluate_pace_with_metrics(text, config=config, chapter_card=card)

        self.assertGreater(metrics.action_hits, 0)
        self.assertGreater(metrics.dialogue_ratio, 0)
        self.assertFalse(has_blocking_issue(issues))


if __name__ == "__main__":
    unittest.main()
