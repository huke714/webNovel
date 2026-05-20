import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.services.outline_revision import resolve_revise_from_order


class OutlineRevisionTest(unittest.TestCase):
    def test_resolve_manual_order(self) -> None:
        chapters = [
            SimpleNamespace(order_index=1, content="", summary=""),
            SimpleNamespace(order_index=2, content="", summary=""),
            SimpleNamespace(order_index=3, content="", summary=""),
        ]
        self.assertEqual(resolve_revise_from_order(chapters, from_order_index=2), 2)

    def test_resolve_auto_after_written(self) -> None:
        chapters = [
            SimpleNamespace(order_index=1, content="第一句。第二句。第三句。", summary=""),
            SimpleNamespace(order_index=2, content="", summary=""),
        ]
        self.assertEqual(
            resolve_revise_from_order(chapters, auto_from_after_written=True),
            2,
        )


if __name__ == "__main__":
    unittest.main()
