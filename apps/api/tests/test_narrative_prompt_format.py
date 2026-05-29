from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))
sys.path.insert(0, str(ROOT / "packages" / "prompts"))

from app.workflows.narrative_prompt_format import (  # noqa: E402
    build_compact_narrative_context,
    collect_injected_foreshadowing,
    format_for_prompt,
)


class NarrativePromptFormatTest(unittest.TestCase):
    def test_format_for_prompt_includes_protagonist_and_locations(self) -> None:
        text = format_for_prompt(
            {
                "book": {"title": "测试书", "genre": "玄幻", "target_words": 100000, "protagonist_name": "林凡"},
                "chapter": {"order_index": 3, "title": "第三章"},
                "timeline": {"character_locations": {"林凡": "青云宗"}},
                "characters": [{"name": "林凡", "latest_state": {"mood": "警惕"}}],
            }
        )
        self.assertIn("林凡", text)
        self.assertIn("青云宗", text)
        self.assertNotIn('{"book"', text)

    def test_build_compact_scene_and_beat_plans(self) -> None:
        ctx = build_compact_narrative_context(
            runtime_state={"arc_recommendations": [{"arc_name": "崛起弧", "action": "兑现爽点"}]},
            scene_plan_data={
                "scenes": [
                    {
                        "scene_id": "scene_01",
                        "location": "客栈",
                        "goal": "试探",
                        "conflict": "被识破",
                        "participants": ["林凡"],
                    }
                ]
            },
            beat_plan_data={
                "beats": [{"index": 1, "scene_id": "scene_01", "beat": "进门", "outcome": "引起注意"}]
            },
            gate_report_data={"status": "passed", "issues": []},
        )
        self.assertIn("scene_01", ctx["scene_plan"])
        self.assertIn("进门", ctx["beat_plan"])
        self.assertIn("Gate 状态", ctx["gate_report"])
        self.assertIn("崛起弧", ctx["arc_recommendations"])

    def test_collect_injected_foreshadowing_dedupes(self) -> None:
        items = collect_injected_foreshadowing(
            {"foreshadow_graph": {"recommendations": [{"id": "a1", "hint": "回收甲"}]}},
            [{"id": "a1", "description": "伏笔甲"}],
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "a1")


if __name__ == "__main__":
    unittest.main()
