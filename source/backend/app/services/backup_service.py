"""Local ZIP backup export and validated restore for library data and media."""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from ..config import Settings
from ..db import get_connection
from ..fts import rebuild_card_fts

MEDIA_FILE_RE = r"^media/(thumbs/)?[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp|gif)$"

TABLE_ORDER = [
    "cards",
    "categories",
    "card_categories",
    "tags",
    "card_tags",
    "media",
    "card_links",
]

_MEDIA_COLUMNS = (
    "id",
    "card_id",
    "filename",
    "thumb_filename",
    "mime_type",
    "size_bytes",
    "ocr_status",
    "ocr_text",
    "ocr_error",
    "created_at",
)


def _dump_rows(conn: sqlite3.Connection, table: str) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    return [dict(row) for row in rows]


def export_library_zip(settings: Settings) -> bytes:
    conn = get_connection(settings)
    try:
        library: dict[str, Any] = {"version": 1}
        for table in TABLE_ORDER:
            library[table] = _dump_rows(conn, table)
    finally:
        conn.close()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("library.json", json.dumps(library, ensure_ascii=False))
        if settings.media_dir.exists():
            for p in sorted(settings.media_dir.rglob("*")):
                if not p.is_file():
                    continue
                zf.write(p, arcname=f"media/{p.name}")
        if settings.thumbs_dir.exists():
            for p in sorted(settings.thumbs_dir.rglob("*")):
                if not p.is_file():
                    continue
                zf.write(p, arcname=f"media/thumbs/{p.name}")
    return buf.getvalue()


def validate_zip_archive(zf: zipfile.ZipFile) -> dict[str, Any]:
    import re

    if "library.json" not in zf.namelist():
        raise ValueError("invalid_backup")
    try:
        library = json.loads(zf.read("library.json"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("invalid_backup") from exc

    if not isinstance(library, dict):
        raise ValueError("invalid_backup")

    media_re = re.compile(MEDIA_FILE_RE)
    for name in zf.namelist():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or name.startswith("/") or "\\" in name:
            raise ValueError("invalid_backup")
        if name == "library.json":
            continue
        if media_re.match(name):
            continue
        raise ValueError("invalid_backup")
    return library


def _table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _insert_rows(
    conn: sqlite3.Connection,
    table: str,
    rows: list[dict[str, Any]],
    mode: str,
) -> int:
    if not rows:
        return 0
    valid = set(_table_columns(conn, table))
    columns = [c for c in rows[0].keys() if c in valid]
    placeholders = ", ".join(["?"] * len(columns))
    col_list = ", ".join(columns)
    action = "REPLACE" if mode == "replace" else "IGNORE"
    sql = f"INSERT OR {action} INTO {table} ({col_list}) VALUES ({placeholders})"
    before = conn.total_changes
    conn.executemany(sql, [tuple(row.get(col) for col in columns) for row in rows])
    return conn.total_changes - before


def import_library_zip(settings: Settings, zip_bytes: bytes, mode: str) -> dict[str, int]:
    if mode not in ("merge", "replace"):
        raise ValueError(f"invalid mode: {mode}")

    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("invalid_backup") from exc
    with zf_ctx as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError("invalid_backup")
        library = validate_zip_archive(zf)

    settings.ensure_data_dirs()
    conn = get_connection(settings)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN")
        if mode == "replace":
            for table in (
                "cards_fts",
                "card_links",
                "media",
                "card_tags",
                "card_categories",
                "tags",
                "categories",
                "cards",
            ):
                conn.execute(f"DELETE FROM {table}")
            for directory in (settings.media_dir, settings.thumbs_dir):
                if not directory.exists():
                    continue
                for p in directory.iterdir():
                    if p.is_file():
                        p.unlink()

        cards_rows = library.get("cards") or []
        _insert_rows(conn, "cards", cards_rows, mode)
        cards_imported = len(cards_rows)
        _insert_rows(conn, "categories", library.get("categories") or [], mode)
        _insert_rows(conn, "card_categories", library.get("card_categories") or [], mode)
        _insert_rows(conn, "tags", library.get("tags") or [], mode)
        _insert_rows(conn, "card_tags", library.get("card_tags") or [], mode)
        media_rows = library.get("media") or []
        # Older exports may lack newer media columns; fill defaults for missing keys.
        _insert_rows(conn, "media", media_rows, mode)
        media_imported = len(media_rows)
        links_rows = library.get("card_links") or []
        _insert_rows(conn, "card_links", links_rows, mode)
        links_imported = len(links_rows)

        for card in library.get("cards") or []:
            rebuild_card_fts(conn, card["id"])

        conn.commit()

        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            for name in zf.namelist():
                if not name.startswith("media/"):
                    continue
                if name.endswith("/"):
                    continue
                target_rel = name[len("media/") :]
                if target_rel.startswith("thumbs/"):
                    target = settings.thumbs_dir / target_rel[len("thumbs/") :]
                else:
                    target = settings.media_dir / target_rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(name))

        return {
            "mode": mode,
            "cards_imported": cards_imported,
            "media_imported": media_imported,
            "links_imported": links_imported,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
