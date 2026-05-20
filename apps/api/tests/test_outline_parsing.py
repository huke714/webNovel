from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.outline_parsing import parse_outline_json


class OutlineParsingTest(unittest.TestCase):
    def test_parse_outline_json_from_fenced_payload(self) -> None:
        payload = '```json\n{"chapters":[{"title":"A","core_events":["x"]}]}\n```'
        data = parse_outline_json(payload, expected_chapters=1)
        self.assertEqual(len(data["chapters"]), 1)

    def test_parse_outline_json_with_trailing_commas(self) -> None:
        payload = '{"chapters":[{"title":"A",}],}'
        data = parse_outline_json(payload, expected_chapters=1)
        self.assertEqual(data["chapters"][0]["title"], "A")


if __name__ == "__main__":
    unittest.main()
