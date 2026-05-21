from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))
sys.path.insert(0, str(ROOT / "packages" / "prompts"))
sys.path.insert(0, str(ROOT / "packages" / "model-router"))

from app.services.narrative_state.beat_planner import fallback_beat_plan  # noqa: E402
from app.services.narrative_state.character_machine import validate_character_behavior  # noqa: E402
from app.services.narrative_state.event_log import diff_states, stable_state_hash  # noqa: E402
from app.services.narrative_state.relationship_engine import (  # noqa: E402
    _merge_graph_payload_with_existing,
    validate_relationship_actions,
)
from app.services.narrative_state.relationship_engine import apply_relationship_mutation  # noqa: E402
from app.services.narrative_state.scene_planner import fallback_scene_plan  # noqa: E402
from app.services.narrative_state.timeline_engine import validate_timeline  # noqa: E402
from app.services.narrative_state.world_validator import validate_scene_beat_integrity, validate_world_rules  # noqa: E402


class NarrativeStateEngineTest(unittest.TestCase):
    def test_fallback_scene_plan_uses_outline_events(self) -> None:
        chapter = SimpleNamespace(
            order_index=8,
            title="第八章",
            outline_snapshot={
                "core_events": ["调查账册", "正面对峙"],
                "conflict": "账册缺页",
                "emotion_curve": ["压迫", "爆发"],
                "gain": "拿到线索",
                "hook": "幕后人现身",
            },
        )
        runtime = {
            "book": {"protagonist_name": "沈清漪"},
            "timeline": {"character_locations": {"沈清漪": "侯府账房"}},
        }

        plan = fallback_scene_plan(chapter, runtime)

        self.assertEqual(plan["chapter_order"], 8)
        self.assertEqual(len(plan["scenes"]), 2)
        self.assertEqual(plan["scenes"][0]["participants"], ["沈清漪"])
        self.assertEqual(plan["scenes"][0]["location"], "侯府账房")

    def test_fallback_beat_plan_creates_action_chain(self) -> None:
        chapter = SimpleNamespace(order_index=3)
        scene_plan = {
            "scenes": [
                {
                    "scene_id": "scene_01",
                    "goal": "试探男主",
                    "conflict": "男主反问",
                    "expected_state_change": {"trust": 3},
                }
            ]
        }

        plan = fallback_beat_plan(chapter, scene_plan)

        self.assertEqual(plan["chapter_order"], 3)
        self.assertEqual(len(plan["beats"]), 3)
        self.assertIn("试探男主", plan["beats"][0]["beat"])

    def test_timeline_validation_reports_missing_travel(self) -> None:
        scene_plan = {
            "scenes": [
                {
                    "location": "皇城司",
                    "participants": ["沈清漪"],
                }
            ]
        }
        timeline = {"character_locations": {"沈清漪": "侯府"}}

        issues = validate_timeline(scene_plan, timeline)

        self.assertEqual(issues[0]["category"], "timeline.location")
        self.assertEqual(issues[0]["severity"], "block")
        self.assertIn("沈清漪", issues[0]["message"])

    def test_relationship_mutation_clamps_scores(self) -> None:
        current = {"trust": 96, "intimacy": 10, "hostility": 3, "stage": "试探"}
        updated = apply_relationship_mutation(
            current,
            {
                "trust_delta": 12,
                "intimacy_delta": -20,
                "hostility_delta": 5,
                "stage": "合作",
                "reason": "共同破局",
            },
        )

        self.assertEqual(updated["trust"], 100)
        self.assertEqual(updated["intimacy"], 0)
        self.assertEqual(updated["stage"], "合作")
        self.assertEqual(updated["last_major_event"], "共同破局")

    def test_relationship_stage_cannot_jump_too_far(self) -> None:
        updated = apply_relationship_mutation(
            {"stage": "试探", "trust": 50, "intimacy": 20, "hostility": 10},
            {"stage": "生死相依"},
        )

        self.assertEqual(updated["stage"], "合作")

    def test_gate_character_forbidden_behavior(self) -> None:
        runtime = {
            "characters": [
                {
                    "name": "沈清漪",
                    "machine": {
                        "forbidden_behaviors": ["无条件信任男主"],
                        "emotion_state": {"仇恨": 80},
                    },
                }
            ]
        }
        scene_plan = {
            "scenes": [
                {
                    "goal": "沈清漪无条件信任男主并深情告白",
                    "participants": ["沈清漪"],
                }
            ]
        }

        issues = validate_character_behavior(runtime, scene_plan)

        self.assertTrue(any(i["category"] == "character.forbidden_behavior" for i in issues))

    def test_gate_relationship_forbidden_action(self) -> None:
        runtime = {
            "relationships": [
                {
                    "source": "沈清漪",
                    "target": "赵景川",
                    "intimacy": 18,
                    "forbidden_actions": ["深情拥抱"],
                }
            ]
        }
        scene_plan = {
            "scenes": [
                {
                    "goal": "二人深情拥抱",
                    "participants": ["沈清漪", "赵景川"],
                }
            ]
        }

        issues = validate_relationship_actions(runtime, scene_plan)

        self.assertTrue(any(i["category"] == "relationship.forbidden_action" for i in issues))

    def test_relationship_sync_preserves_mutated_dynamic_state(self) -> None:
        graph_payload = {
            "source": "沈清漪",
            "target": "赵景川",
            "relation": "夫妻",
            "trust": 50,
            "intimacy": 20,
            "hostility": 45,
            "stage": "试探",
        }
        existing = {
            "source": "沈清漪",
            "target": "赵景川",
            "relation": "夫妻",
            "trust": 67,
            "intimacy": 35,
            "hostility": 32,
            "stage": "合作",
            "mutation_history": [{"reason": "共同破局"}],
        }

        merged = _merge_graph_payload_with_existing(graph_payload, existing)

        self.assertEqual(merged["trust"], 67)
        self.assertEqual(merged["intimacy"], 35)
        self.assertEqual(merged["stage"], "合作")
        self.assertEqual(merged["mutation_history"][0]["reason"], "共同破局")

    def test_prompt_json_examples_close_character_updates(self) -> None:
        templates = [
            ROOT / "packages" / "prompts" / "webnovel_prompts" / "templates" / "chapter_generate.j2",
            ROOT / "packages" / "prompts" / "webnovel_prompts" / "templates" / "chapter_generate_slow.j2",
            ROOT / "packages" / "prompts" / "webnovel_prompts" / "templates" / "chapter_regenerate.j2",
        ]

        for path in templates:
            text = path.read_text(encoding="utf-8")
            self.assertIn('"character_state_updates": [{"character_id":', text)
            self.assertIn('"changes": {}}]', text, path.name)
            self.assertNotIn('"changes": {}]', text, path.name)

    def test_event_diff_reports_changed_paths(self) -> None:
        diff = diff_states({"timeline": {"day": 1}}, {"timeline": {"day": 2}})

        self.assertEqual(diff["changed"], 1)
        self.assertEqual(diff["changes"][0]["path"], "timeline.day")
        self.assertEqual(stable_state_hash({"b": 1, "a": 2}), stable_state_hash({"a": 2, "b": 1}))

    def test_world_validator_blocks_forbidden_rule_break(self) -> None:
        runtime = {"world": {"forbidden_breaks": ["禁止复活死人"]}}
        scene_plan = {"scenes": [{"goal": "主角尝试复活死人"}]}
        beat_plan = {"beats": [{"scene_id": "scene_01", "index": 1, "beat": "复活死人"}]}

        issues = validate_world_rules(runtime, scene_plan, beat_plan)

        self.assertTrue(any(i["category"] == "world.rule_break" for i in issues))

    def test_scene_beat_integrity_blocks_missing_scene_coverage(self) -> None:
        runtime = {"characters": [{"name": "沈清漪"}]}
        scene_plan = {"scenes": [{"scene_id": "scene_02", "participants": ["沈清漪"]}]}
        beat_plan = {"beats": [{"scene_id": "scene_01", "index": 1, "beat": "进入场景"}]}

        issues = validate_scene_beat_integrity(runtime, scene_plan, beat_plan)

        self.assertTrue(any(i["category"] == "beat.scene_coverage" for i in issues))


if __name__ == "__main__":
    unittest.main()
