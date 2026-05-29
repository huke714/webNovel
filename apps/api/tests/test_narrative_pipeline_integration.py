"""Integration-style tests with mocked LLM (no DB)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

_PIPELINE_AVAILABLE = True
try:
    from app.services.narrative_state.hard_rules import build_repair_hints, run_hard_rules  # noqa: E402
except ModuleNotFoundError:
    _PIPELINE_AVAILABLE = False


class NarrativePipelineIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        if not _PIPELINE_AVAILABLE:
            self.skipTest("API dependencies not installed; see apps/api/tests/README.md")

    def test_gate_blocked_error_has_repair_hints(self) -> None:
        issues = [{"severity": "block", "category": "beat.empty", "message": "empty", "source": "hard"}]
        hints = build_repair_hints(issues)
        self.assertGreaterEqual(len(hints), 1)

    def test_three_chapter_timeline_monotonic(self) -> None:
        """Simulate planning drift: non-monotonic timeline should hard-block."""
        for chapter_order in (1, 2, 3):
            issues = run_hard_rules(
                {"book": {"protagonist_name": "甲"}, "chapter": {"order_index": chapter_order}, "timeline": {}, "relationships": []},
                {
                    "scenes": [
                        {"scene_id": "a", "timeline_index": 2, "location": "L", "participants": ["甲"], "goal": "g", "conflict": "c"},
                        {"scene_id": "b", "timeline_index": 1, "location": "L", "participants": ["甲"], "goal": "g2", "conflict": "c2"},
                    ]
                },
                {"beats": [{"index": 1, "timeline_index": 1, "scene_id": "b", "beat": "x"}]},
            )
            self.assertTrue(any(i.get("category") == "timeline.scene_index_non_monotonic" for i in issues))


if __name__ == "__main__":
    unittest.main()
