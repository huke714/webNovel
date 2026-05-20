from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.outline_foreshadowing import normalize_foreshadowing_entries


class OutlineForeshadowingTest(unittest.TestCase):
    def test_normalize_entries_filters_invalid_items(self) -> None:
        data = {
            "foreshadowings": [
                {"description": "伏笔A", "importance": "high", "plant_chapter_index": 2},
                {"desc": "伏笔B", "importance": "unknown", "chapter_index": "x"},
                {"description": ""},
                "not-a-dict",
            ]
        }
        out = normalize_foreshadowing_entries(data)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["importance"], "high")
        self.assertEqual(out[1]["importance"], "medium")
        self.assertIsNone(out[1]["plant_chapter_index"])


if __name__ == "__main__":
    unittest.main()
