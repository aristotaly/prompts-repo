from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.config import Settings
from app.db import get_connection, init_db, utc_now_iso


def _init_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "library.db"
    init_db(db_path)
    return db_path


def test_pragmas_wal_and_foreign_keys(tmp_path: Path) -> None:
    db_path = _init_db(tmp_path)
    conn = get_connection(db_path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_cards_fts_columns_in_contract_order(tmp_path: Path) -> None:
    db_path = _init_db(tmp_path)
    conn = get_connection(db_path)
    try:
        columns = conn.execute("PRAGMA table_info(cards_fts)").fetchall()
    finally:
        conn.close()
    assert [row["name"] for row in columns] == [
        "card_id",
        "title",
        "tags",
        "categories",
        "body_text",
        "ocr_text",
        "link_text",
    ]


def test_init_db_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "library.db"
    init_db(db_path)
    init_db(db_path)

    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT COUNT(*) AS count FROM schema_migrations").fetchone()
    finally:
        conn.close()
    assert row["count"] == 1


def test_concurrent_cards_writes_have_no_operational_errors(tmp_path: Path) -> None:
    db_path = _init_db(tmp_path)

    def insert_card(i: int) -> None:
        conn = get_connection(db_path)
        try:
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO cards (id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (f"card-{i}", f"Card {i}", now, now),
            )
            conn.commit()
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(insert_card, i) for i in range(64)]
        for future in futures:
            future.result()

    conn = get_connection(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) AS count FROM cards").fetchone()["count"]
    finally:
        conn.close()
    assert count == 64


def _make_settings(**kwargs: str) -> Settings:
    return Settings(**kwargs)


def test_cors_origin_list_parses_exact_origins() -> None:
    settings = _make_settings(cors_origins="https://example.com, https://app.example.com")
    assert settings.cors_origin_list == ["https://example.com", "https://app.example.com"]


def test_cors_origin_list_rejects_wildcards() -> None:
    settings = _make_settings(cors_origins="https://*.example.com")
    with pytest.raises(ValueError):
        _ = settings.cors_origin_list


def test_cards_table_includes_generation_metadata_columns(tmp_path: Path) -> None:
    db_path = _init_db(tmp_path)
    conn = get_connection(db_path)
    try:
        columns = conn.execute("PRAGMA table_info(cards)").fetchall()
    finally:
        conn.close()
    names = {row["name"] for row in columns}
    assert {"model", "seed", "negative_prompt"} <= names


def test_default_unattached_media_ttl_hours() -> None:
    assert Settings().unattached_media_ttl_hours == 24


def test_utc_now_iso_format() -> None:
    now = utc_now_iso()
    assert now.endswith("Z")
    assert len(now) == 20
    assert now[10] == "T"
