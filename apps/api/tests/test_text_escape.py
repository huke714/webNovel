from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.text_escape import escape_fstring


class TextEscapeTest(unittest.TestCase):
    def test_escape_fstring_braces(self) -> None:
        self.assertEqual(escape_fstring("{name} -> {value}"), "{{name}} -> {{value}}")


if __name__ == "__main__":
    unittest.main()
