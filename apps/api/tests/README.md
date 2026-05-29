# API tests

## Setup

From repo root:

```bash
cd apps/api
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -e ".[dev]"
```

## Run

```bash
pytest tests -q
pytest tests --skip-llm -q   # no API keys required
```

Tests add `apps/api` to `sys.path` via `conftest.py`.
