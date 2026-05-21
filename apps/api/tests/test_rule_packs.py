"""YAML genre pack loading."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.rules.catalog import apply_pack_config_patch, get_pack, resolve_pack_id_for_book  # noqa: E402


def test_get_pack_xuanhuan_inherits():
    pack = get_pack("xuanhuan")
    assert pack.label == "玄幻"
    assert "升级" in str(pack.config_patch.get("shuangdian", []))


def test_resolve_pack_for_genre():
    book = SimpleNamespace(title="测试", genre="悬疑推理", logline="", metadata_={})
    assert resolve_pack_id_for_book(book) == "suspense"


def test_apply_pack_patch():
    book = SimpleNamespace(title="x", genre="玄幻", logline="", metadata_={})
    data = apply_pack_config_patch({"platform": "番茄"}, book)
    assert data.get("style") == "升级爽文"
