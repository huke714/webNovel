from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))
sys.path.insert(0, str(ROOT / "packages" / "prompts"))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--skip-llm", action="store_true", default=False, help="Skip tests that call LLM")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "llm: requires live LLM API")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--skip-llm"):
        skip = pytest.mark.skip(reason="--skip-llm")
        for item in items:
            if "llm" in item.keywords:
                item.add_marker(skip)
