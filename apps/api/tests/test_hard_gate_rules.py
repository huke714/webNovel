from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

_HARD_RULES_AVAILABLE = True
try:
    from app.services.narrative_state.hard_rules import (  # noqa: E402
        build_repair_hints,
        has_hard_block,
        run_hard_rules,
    )
except ModuleNotFoundError:
    _HARD_RULES_AVAILABLE = False


class HardGateRulesTest(unittest.TestCase):
    def setUp(self) -> None:
        if not _HARD_RULES_AVAILABLE:
            self.skipTest("API dependencies not installed; see apps/api/tests/README.md")

    def test_empty_beat_blocks(self) -> None:
        issues = run_hard_rules(
            {"book": {"protagonist_name": "林凡"}, "timeline": {"character_locations": {"林凡": "A"}}, "relationships": []},
            {"scenes": [{"scene_id": "s1", "timeline_index": 1, "location": "A", "participants": ["林凡"], "goal": "x", "conflict": "y"}]},
            {"beats": []},
        )
        self.assertTrue(has_hard_block(issues))
        self.assertTrue(any(i.get("category") == "beat.empty" for i in issues))

    def test_protagonist_absent_blocks(self) -> None:
        issues = run_hard_rules(
            {"book": {"protagonist_name": "林凡"}, "timeline": {}, "relationships": []},
            {"scenes": [{"scene_id": "s1", "timeline_index": 1, "location": "A", "participants": ["配角"], "goal": "x", "conflict": "y"}]},
            {"beats": [{"index": 1, "timeline_index": 1, "scene_id": "s1", "beat": "行动"}]},
        )
        self.assertTrue(any(i.get("category") == "character.protagonist_absent" for i in issues))

    def test_unknown_character_location_does_not_block_scene_location(self) -> None:
        issues = run_hard_rules(
            {"book": {"protagonist_name": "林凡"}, "timeline": {"character_locations": {"林凡": "未定地点"}}, "relationships": []},
            {"scenes": [{"scene_id": "s1", "timeline_index": 1, "location": "林凡的住处", "participants": ["林凡"], "goal": "x", "conflict": "y"}]},
            {"beats": [{"index": 1, "timeline_index": 1, "scene_id": "s1", "beat": "行动"}]},
        )
        self.assertFalse(any(i.get("category") == "timeline.location" for i in issues))

    def test_repair_hints_present(self) -> None:
        issues = [{"severity": "block", "category": "beat.empty", "source": "hard"}]
        hints = build_repair_hints(issues)
        self.assertTrue(any(h.get("action") == "replan_beat" for h in hints))


if __name__ == "__main__":
    unittest.main()
