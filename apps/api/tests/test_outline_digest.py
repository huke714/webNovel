from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.outline_digest import summarize_planned_chapters


class OutlineDigestTest(unittest.TestCase):
    def test_summarize_planned_chapters_isolated_tail(self) -> None:
        chapters = [
            {"title": f"第{i}章", "core_events": [f"事件{i}A", f"事件{i}B"]} for i in range(1, 6)
        ]
        text = summarize_planned_chapters(chapters, tail=3, isolated=True)
        self.assertIn("仅摘录衔接用最近", text)
        self.assertIn("本批须在当阶段范围内独立展开", text)


if __name__ == "__main__":
    unittest.main()
