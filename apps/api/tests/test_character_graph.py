from __future__ import annotations

import importlib.util
import sys
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))
sys.path.insert(0, str(ROOT / "packages" / "prompts"))

REGISTRY_PATH = ROOT / "packages" / "prompts" / "webnovel_prompts" / "registry.py"
_SPEC = importlib.util.spec_from_file_location("prompt_registry", REGISTRY_PATH)
assert _SPEC and _SPEC.loader
_REG = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_REG)

try:
    from app.services.character_graph import (
        apply_corrections_to_graph,
        build_seed_graph,
        enrich_visual_exports,
        infer_relation_type,
        parse_llm_graph_payload,
        relation_color,
        role_level_size,
    )
    from webnovel_shared.schemas import CharacterGraphData, CharacterGraphEdge, CharacterGraphNode
except ModuleNotFoundError as exc:
    infer_relation_type = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None


class CharacterGraphUtilTest(unittest.TestCase):
    def setUp(self) -> None:
        if IMPORT_ERROR is not None:
            self.skipTest(f"API dependency unavailable: {IMPORT_ERROR}")

    def test_infer_relation_type_emotion(self) -> None:
        assert infer_relation_type("恋人") == "emotion"
        assert infer_relation_type("死敌") == "enemy"
        assert infer_relation_type("师徒") == "mentor"

    def test_relation_color_mapping(self) -> None:
        assert relation_color("emotion") == "#ff6ea0"
        assert relation_color("enemy") == "#ff4d4f"

    def test_role_level_size(self) -> None:
        assert role_level_size("主角") == 100
        assert role_level_size("普通角色") == 40

    def test_build_seed_graph_from_characters(self) -> None:
        book = SimpleNamespace(
            metadata_={"protagonist_name": "顾言"},
            genre="玄幻",
        )
        cid_a = uuid.uuid4()
        cid_b = uuid.uuid4()
        chars = [
            SimpleNamespace(
                id=cid_a,
                name="顾言",
                appearance="",
                personality_tags=[],
                goals="世子",
                golden_finger="",
                weaknesses="",
                relations=[{"target": "苏清雪", "relation": "恋人"}],
            ),
            SimpleNamespace(
                id=cid_b,
                name="苏清雪",
                appearance="",
                personality_tags=[],
                goals="",
                golden_finger="",
                weaknesses="",
                relations=[],
            ),
        ]
        graph = build_seed_graph(book, chars, chapter_order=3)
        self.assertEqual(len(graph.nodes), 2)
        self.assertGreaterEqual(len(graph.edges), 1)
        self.assertTrue(graph.mermaid.startswith("graph TD"))
        self.assertIn("series", graph.echarts)

    def test_apply_corrections_overrides_relation(self) -> None:
        graph = CharacterGraphData(
            chapter=10,
            nodes=[
                CharacterGraphNode(id="a", name="顾言", size=80),
                CharacterGraphNode(id="b", name="苏清雪", size=60),
            ],
            edges=[
                CharacterGraphEdge(
                    source="a",
                    target="b",
                    relation="恋人",
                    relationType="emotion",
                    strength=9,
                    color="#ff6ea0",
                )
            ],
        )
        corr = SimpleNamespace(
            source_name="顾言",
            target_name="苏清雪",
            relation="死敌",
            strength=8,
            bidirectional=True,
            relation_type="enemy",
            reason="决裂",
            chapter_order=20,
        )
        updated = apply_corrections_to_graph(graph, [corr], chapter_order=20)
        enemy_edges = [e for e in updated.edges if e.relation == "死敌"]
        self.assertEqual(len(enemy_edges), 1)
        self.assertEqual(enemy_edges[0].color, "#ff4d4f")
        self.assertTrue(enemy_edges[0].locked)

    def test_parse_llm_graph_payload(self) -> None:
        cid = uuid.uuid4()
        chars = [SimpleNamespace(id=cid, name="顾言")]
        raw = {
            "chapter": 5,
            "nodes": [{"id": "顾言", "name": "顾言", "roleLevel": "主角"}],
            "edges": [{"source": "顾言", "target": "萧临风", "relation": "仇敌", "strength": 7}],
        }
        graph = parse_llm_graph_payload(raw, chars)
        self.assertEqual(graph.nodes[0].id, str(cid))
        self.assertEqual(graph.edges[0].relationType, "enemy")


class CharacterGraphPromptRegistryTest(unittest.TestCase):
    def test_character_graph_template_registered(self) -> None:
        self.assertEqual(
            _REG.resolve_template_name(_REG.PromptTemplate.CHARACTER_GRAPH_UPDATE),
            "character_graph_update.j2",
        )


if __name__ == "__main__":
    unittest.main()
