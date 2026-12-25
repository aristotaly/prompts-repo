from contextlib import contextmanager
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    body_html TEXT NOT NULL DEFAULT '',
    body_text TEXT NOT NULL DEFAULT '',
    card_type TEXT NOT NULL DEFAULT 'general',
    color TEXT NOT NULL DEFAULT 'default',
    pinned INTEGER NOT NULL DEFAULT 0,
    favorite INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0,
    model TEXT DEFAULT NULL,
    seed TEXT DEFAULT NULL,
    negative_prompt TEXT DEFAULT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS card_categories (
    card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    PRIMARY KEY (card_id, category_id)
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS card_tags (
    card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (card_id, tag_id)
);

CREATE TABLE IF NOT EXISTS media (
    id TEXT PRIMARY KEY,
    card_id TEXT REFERENCES cards(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    thumb_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    ocr_status TEXT NOT NULL DEFAULT 'pending',
    ocr_text TEXT NOT NULL DEFAULT '',
    ocr_error TEXT DEFAULT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS card_links (
    id TEXT PRIMARY KEY,
    card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    extracted_text TEXT NOT NULL DEFAULT '',
    fallback_notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    error_message TEXT DEFAULT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS cards_fts USING fts5(
    card_id UNINDEXED,
    title,
    tags,
    categories,
    body_text,
    ocr_text,
    link_text,
    tokenize='unicode61'
);
"""


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class ClosingConnection(sqlite3.Connection):
    """Connection whose context manager also closes it (routers use 'with get_connection() as conn')."""

    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


def get_connection(db_path=None) -> sqlite3.Connection:
    """Open a SQLite connection. Accepts a path, a Settings object, or None (active settings)."""
    db_path = resolve_db_path(db_path)
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, factory=ClosingConnection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_db(db_path=None) -> None:
    if isinstance(db_path, sqlite3.Connection):
        conn = db_path
        close_conn = False
    else:
        conn = get_connection(db_path)
        close_conn = True
    try:
        conn.executescript(_SCHEMA_SQL)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (1, ?)",
            (utc_now_iso(),),
        )
        conn.commit()
    finally:
        if close_conn:
            conn.close()


def current_settings():
    """Return the active Settings.

    Honors FastAPI dependency overrides on Settings (used by tests to point the
    app at a temporary data directory), then app.state.settings, else defaults.
    """
    import sys

    from app.config import Settings

    main = sys.modules.get("app.main")
    app = getattr(main, "app", None) if main is not None else None
    if app is not None:
        override = app.dependency_overrides.get(Settings)
        if override is not None:
            try:
                candidate = override()
            except TypeError:
                candidate = None
            if isinstance(candidate, Settings):
                return candidate
        state_settings = getattr(app.state, "settings", None)
        if isinstance(state_settings, Settings):
            return state_settings
    return Settings()


def resolve_db_path(target=None) -> Path:
    if target is None:
        return Path(current_settings().db_path)
    if isinstance(target, (str, Path)):
        return Path(target)
    db_path = getattr(target, "db_path", None)
    if db_path is not None:
        return Path(db_path)
    raise TypeError(f"cannot resolve a database path from {target!r}")


def get_conn(db_path=None) -> sqlite3.Connection:
    return get_connection(db_path)


def tx(db_path=None):
    """Transaction context: commit on success, rollback on error, always close."""
    return _tx(db_path)

@contextmanager
def _tx(db_path=None):
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
