from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

import json
import uuid

from app.services.character_graph_rules import (
    infer_relation_type,
    json_safe,
    normalize_string_list,
    relation_color,
    role_level_size,
    sanitize_graph_dict,
)


class CharacterGraphRulesTest(unittest.TestCase):
    def test_infer_relation_type(self) -> None:
        self.assertEqual(infer_relation_type("恋人"), "emotion")
        self.assertEqual(infer_relation_type("死敌"), "enemy")
        self.assertEqual(infer_relation_type("师徒"), "mentor")
        self.assertEqual(infer_relation_type("背叛"), "betrayal")

    def test_relation_color(self) -> None:
        self.assertEqual(relation_color("emotion"), "#ff6ea0")
        self.assertEqual(relation_color("enemy"), "#ff4d4f")

    def test_role_level_size(self) -> None:
        self.assertEqual(role_level_size("主角"), 100)
        self.assertEqual(role_level_size("普通角色"), 40)

    def test_normalize_string_list_from_edge_dicts(self) -> None:
        items = [
            {"source": "顾言", "target": "苏清雪", "relation": "恋人", "strength": 9},
            "另一条",
        ]
        out = normalize_string_list(items)
        self.assertEqual(len(out), 2)
        self.assertIn("顾言", out[0])
        self.assertIn("苏清雪", out[0])
        self.assertEqual(out[1], "另一条")

    def test_json_safe_uuid(self) -> None:
        uid = uuid.uuid4()
        data = {"nodes": [{"character_id": uid}], "edges": [{"source": uid, "target": "b"}]}
        out = json_safe(data)
        json.dumps(out)
        self.assertEqual(out["nodes"][0]["character_id"], str(uid))

    def test_sanitize_graph_dict(self) -> None:
        data = {
            "mainLoveLine": [{"source": "a", "target": "b", "relation": "恋人"}],
            "villainNetwork": [{"name": "反派网"}],
        }
        fixed = sanitize_graph_dict(data)
        self.assertIsInstance(fixed["mainLoveLine"][0], str)
        self.assertEqual(fixed["villainNetwork"][0], "反派网")


if __name__ == "__main__":
    unittest.main()
