from __future__ import annotations

import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

try:
    from app.services.character_roster import clear_story_cast
except ModuleNotFoundError as exc:
    clear_story_cast = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None


class FakeDb:
    def __init__(self) -> None:
        self.statements = []
        self.flushed = False

    async def execute(self, statement):
        self.statements.append(statement)

    async def flush(self) -> None:
        self.flushed = True


class CharacterRosterTest(unittest.IsolatedAsyncioTestCase):
    async def test_clear_story_cast_deletes_states_before_characters(self) -> None:
        if IMPORT_ERROR is not None:
            self.skipTest(f"API dependency unavailable: {IMPORT_ERROR}")
        assert clear_story_cast is not None

        db = FakeDb()

        await clear_story_cast(db, uuid.uuid4())

        self.assertEqual([stmt.table.name for stmt in db.statements], ["character_states", "characters"])
        self.assertTrue(db.flushed)


if __name__ == "__main__":
    unittest.main()
