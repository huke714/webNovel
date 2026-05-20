from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = ROOT / "packages" / "prompts" / "webnovel_prompts" / "registry.py"
_SPEC = importlib.util.spec_from_file_location("prompt_registry", REGISTRY_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"无法加载模块: {REGISTRY_PATH}")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
PromptTemplate = _MODULE.PromptTemplate
resolve_template_name = _MODULE.resolve_template_name


class PromptRegistryTest(unittest.TestCase):
    def test_resolve_known_template(self) -> None:
        self.assertEqual(
            resolve_template_name(PromptTemplate.CHAPTER_GENERATE),
            "chapter_generate.j2",
        )

    def test_resolve_pace_fix_template(self) -> None:
        self.assertEqual(resolve_template_name(PromptTemplate.PACE_FIX), "pace_fix.j2")

    def test_resolve_character_graph_template(self) -> None:
        self.assertEqual(
            resolve_template_name(PromptTemplate.CHARACTER_GRAPH_UPDATE),
            "character_graph_update.j2",
        )

    def test_resolve_unknown_template_raises(self) -> None:
        with self.assertRaises(ValueError):
            resolve_template_name("unknown_template.j2")

if __name__ == "__main__":
    unittest.main()
