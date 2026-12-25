# Phase 01: Backend Project Config & WAL SQLite Schema
**Tier: DEEPSEEK**

## Goal
Scaffold the Python backend package, env-based settings (Tailscale-ready host/port and separated CORS config), and WAL-mode SQLite schema initializer (`R3`).

## Context to Read (Batch in 1 Turn)
- `docs/00_INDEX.md` — Directory layout, env vars, and NIM rules.
- `docs/SPEC_API.md` — Section 1 (`Flat SQLite Schema`).

## Files to Create / Modify (Max 4)
- CREATE `backend/pyproject.toml` — Dependencies, pytest config (`pythonpath = ["."]`), and ruff config (`line-length = 100`, `target-version = "py311"`).
- CREATE `backend/app/config.py` — `Settings` class using `pydantic-settings` and `ensure_data_dirs()`.
- CREATE `backend/app/db.py` — `get_connection()`, `init_db()`, and `utc_now_iso()`.
- CREATE `backend/tests/test_db_config.py` — Tests for env parsing, WAL/FK pragmas, schema creation, and concurrent threaded writes (`R3`).

## Do Not Touch (Guardrails)
- Do not create FastAPI routes, sanitizer, or frontend files in this phase.
- Do not add ORM libraries (use stdlib `sqlite3` directly).

## Implementation Steps
1. Create `backend/pyproject.toml`:
   - Dependencies: `fastapi`, `uvicorn[standard]`, `pydantic-settings`, `python-multipart`, `nh3`, `httpx`, `beautifulsoup4`, `pillow`, `pytesseract`, `pytest`, `ruff`.
   - `[tool.pytest.ini_options]`: `pythonpath = ["."]`, `testpaths = ["tests"]`.
   - `[tool.ruff]`: `line-length = 100`, `target-version = "py311"`.
2. In `backend/app/config.py`, define `Settings(BaseSettings)`:
   - Fields: `app_host: str = "127.0.0.1"`, `app_port: int = 8000`, `data_dir: Path = Path("./data")`, `cors_origins: str = ""`, `cors_origin_regex: str = r"^(chrome|moz)-extension://[a-zA-Z0-9-]+$"`, `max_upload_mb: int = 15`, `link_timeout_sec: int = 10`, `unattached_media_ttl_hours: int = 24` (env `UNATTACHED_MEDIA_TTL_HOURS`; `ge=1`).
   - Properties: `db_path` (`data_dir / "library.db"`), `media_dir` (`data_dir / "media"`), `thumbs_dir` (`data_dir / "media" / "thumbs"`).
   - Property `cors_origin_list`: split `cors_origins` on `,`, strip whitespace, drop empty items, raise `ValueError` if any entry contains `*`.
   - Method `ensure_data_dirs()`: create `data_dir`, `media_dir`, and `thumbs_dir` with `mkdir(parents=True, exist_ok=True)`.
3. In `backend/app/db.py`:
   - `utc_now_iso() -> str`: returns `datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")`.
   - `get_connection(db_path: Path) -> sqlite3.Connection`: sets `row_factory = sqlite3.Row`, runs `PRAGMA journal_mode=WAL;`, `PRAGMA foreign_keys=ON;`, `PRAGMA busy_timeout=5000;`.
   - `init_db(db_path: Path) -> None`: creates all 7 relational tables (including nullable `cards.model`, `cards.seed`, `cards.negative_prompt`) + 7-column `cards_fts` virtual table (`card_id UNINDEXED, title, tags, categories, body_text, ocr_text, link_text, tokenize='unicode61'`), and records `version = 1` in `schema_migrations` via `INSERT OR IGNORE`.
4. In `backend/tests/test_db_config.py`, assert:
   - `PRAGMA journal_mode` equals `'wal'` and `PRAGMA foreign_keys` equals `1`.
   - `PRAGMA table_info(cards_fts)` returns exactly 7 columns in the contract order.
   - Calling `init_db()` twice succeeds idempotently with 1 row in `schema_migrations`.
   - 8 threads inserting distinct `cards` rows concurrently finish with zero `sqlite3.OperationalError`.
   - `cors_origin_list` parses comma-separated exact origins and rejects wildcard strings.
   - `PRAGMA table_info(cards)` includes `model`, `seed`, `negative_prompt`; `Settings().unattached_media_ttl_hours == 24`.

## Acceptance Criteria
- [ ] `backend/pyproject.toml` installs and runs cleanly with `pytest` and `ruff`.
- [ ] `init_db()` creates all tables matching `docs/SPEC_API.md` including 7-column `cards_fts`.
- [ ] Concurrent multi-thread SQLite write test passes with zero lock errors.
- [ ] `cors_origin_list` parses exact origins and rejects wildcards; `cors_origin_regex` defaults to extension origins.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
