from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))


class WorkbenchProductLayerTest(unittest.TestCase):
    def test_models_expose_product_tables(self) -> None:
        try:
            from app import models  # noqa: WPS433
        except ModuleNotFoundError as exc:
            self.skipTest(f"API dependencies not installed: {exc}")

        self.assertEqual(models.AiOperationRun.__tablename__, "ai_operation_runs")
        self.assertEqual(models.ChapterContextSnapshot.__tablename__, "chapter_context_snapshots")
        self.assertEqual(models.NovelDiagnosisReport.__tablename__, "novel_diagnosis_reports")
        self.assertEqual(models.ChapterContinuitySnapshot.__tablename__, "chapter_continuity_snapshots")

    def test_migration_chains_after_existing_generation_run_migration(self) -> None:
        migration = ROOT / "apps" / "api" / "alembic" / "versions" / "008_workbench_product_layer.py"
        text = migration.read_text(encoding="utf-8")

        self.assertIn('revision = "008_workbench_product_layer"', text)
        self.assertIn('down_revision = "007_character_states_deprecated"', text)
        for table in (
            "ai_operation_runs",
            "chapter_context_snapshots",
            "novel_diagnosis_reports",
            "chapter_continuity_snapshots",
        ):
            self.assertIn(table, text)

    def test_book_onboarding_uses_outline_generate_contract(self) -> None:
        onboarding = ROOT / "apps" / "web" / "src" / "components" / "onboarding" / "BookOnboarding.tsx"
        text = onboarding.read_text(encoding="utf-8")

        self.assertIn("chapter_count: 30", text)
        self.assertNotIn("target_chapter_count", text)


if __name__ == "__main__":
    unittest.main()
