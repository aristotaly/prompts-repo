from __future__ import annotations

import sqlite3

import pytest

from app.fts import (
    BM25_WEIGHTS,
    build_fts_query,
    delete_card_fts,
    prune_unused_facets,
    rebuild_card_fts,
    search_card_ids_with_rank,
)


@pytest.fixture()
def conn() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE cards (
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

        CREATE TABLE categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE card_categories (
            card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
            category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            PRIMARY KEY (card_id, category_id)
        );

        CREATE TABLE tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE card_tags (
            card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
            tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
            PRIMARY KEY (card_id, tag_id)
        );

        CREATE TABLE media (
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

        CREATE TABLE card_links (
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

        CREATE VIRTUAL TABLE cards_fts USING fts5(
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
    )
    return connection


def _insert_card(
    conn: sqlite3.Connection,
    card_id: str,
    *,
    title: str = "",
    body_text: str = "",
    model: str | None = None,
    seed: str | None = None,
    negative_prompt: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO cards (
            id, title, body_html, body_text, card_type, color,
            pinned, favorite, archived, model, seed, negative_prompt,
            created_at, updated_at
        ) VALUES (?, ?, '', ?, 'general', 'default', 0, 0, 0, ?, ?, ?, '', '')
        """,
        (card_id, title, body_text, model, seed, negative_prompt),
    )


def _insert_tag(conn: sqlite3.Connection, card_id: str, tag_name: str) -> None:
    conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag_name,))
    tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (tag_name,)).fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO card_tags (card_id, tag_id) VALUES (?, ?)",
        (card_id, tag_id),
    )


def _insert_category(conn: sqlite3.Connection, card_id: str, category_name: str) -> None:
    conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (category_name,))
    category_id = conn.execute(
        "SELECT id FROM categories WHERE name = ?", (category_name,)
    ).fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO card_categories (card_id, category_id) VALUES (?, ?)",
        (card_id, category_id),
    )


def _insert_media(conn: sqlite3.Connection, card_id: str, ocr_text: str) -> None:
    conn.execute(
        """
        INSERT INTO media (
            id, card_id, filename, thumb_filename, mime_type,
            size_bytes, ocr_status, ocr_text, ocr_error, created_at
        ) VALUES (?, ?, 'f.jpg', 't.webp', 'image/jpeg', 10, 'done', ?, NULL, '')
        """,
        (f"{card_id}-media", card_id, ocr_text),
    )


def _insert_link(
    conn: sqlite3.Connection,
    card_id: str,
    *,
    title: str = "",
    extracted_text: str = "",
    fallback_notes: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO card_links (
            id, card_id, url, title, extracted_text, fallback_notes,
            status, error_message, source, created_at, updated_at
        ) VALUES (?, ?, 'https://example.com', ?, ?, ?, 'done', NULL, 'manual', '', '')
        """,
        (f"{card_id}-link", card_id, title, extracted_text, fallback_notes),
    )


def test_bm25_weights_are_seven() -> None:
    assert len(BM25_WEIGHTS) == 7


def test_rebuild_card_fts_inserts_seven_columns(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1", title="Title", body_text="Body")
    rebuild_card_fts(conn, "card1")

    row = conn.execute(
        "SELECT title, tags, categories, body_text, ocr_text, link_text "
        "FROM cards_fts WHERE card_id = 'card1'"
    ).fetchone()
    assert row is not None
    assert row["title"] == "Title"
    assert row["tags"] == ""
    assert row["categories"] == ""
    assert row["body_text"] == "Body"
    assert row["ocr_text"] == ""
    assert row["link_text"] == ""


def test_bm25_query_with_seven_weights_executes(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1", title="Alpha", body_text="some body")
    rebuild_card_fts(conn, "card1")

    query = build_fts_query("Alpha")
    rows = conn.execute(
        """
        SELECT card_id, bm25(cards_fts, 0.0, 10.0, 6.0, 5.0, 2.0, 2.0, 1.5) AS rank
        FROM cards_fts
        WHERE cards_fts MATCH ?
        ORDER BY rank ASC
        """,
        (query,),
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["card_id"] == "card1"


def test_title_match_ranks_above_body_match(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "title_card", title="unique term", body_text="Body")
    _insert_card(conn, "body_card", title="Other", body_text="unique term appears here")
    rebuild_card_fts(conn, "title_card")
    rebuild_card_fts(conn, "body_card")

    results = search_card_ids_with_rank(conn, "unique term")
    assert list(results.keys())[0] == "title_card"
    assert results["title_card"] < results["body_card"]


def test_english_prefix_matches_prompting(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1", title="prompting")
    rebuild_card_fts(conn, "card1")

    assert "card1" in search_card_ids_with_rank(conn, "promp")


def test_hebrew_substring_fallback_matches(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1", body_text="בפרומפט")
    rebuild_card_fts(conn, "card1")

    assert "card1" in search_card_ids_with_rank(conn, "פרומפט")


def test_ocr_text_and_link_fallback_notes_match(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1")
    _insert_media(conn, "card1", "scanned OCR content")
    _insert_link(conn, "card1", fallback_notes="fallback note text")
    rebuild_card_fts(conn, "card1")

    assert "card1" in search_card_ids_with_rank(conn, "scanned")
    assert "card1" in search_card_ids_with_rank(conn, "fallback")


def test_generation_metadata_is_searchable(conn: sqlite3.Connection) -> None:
    _insert_card(
        conn,
        "gen_card",
        model="flux-dev",
        seed="0042",
        negative_prompt="blurry",
    )
    rebuild_card_fts(conn, "gen_card")

    for query in ("flux", "0042", "blurry"):
        assert "gen_card" in search_card_ids_with_rank(conn, query)


def test_delete_card_fts_removes_hits(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1", title="something")
    rebuild_card_fts(conn, "card1")
    assert "card1" in search_card_ids_with_rank(conn, "something")

    delete_card_fts(conn, "card1")
    assert "card1" not in search_card_ids_with_rank(conn, "something")


def test_prune_unused_facets_removes_orphans(conn: sqlite3.Connection) -> None:
    _insert_card(conn, "card1")
    _insert_category(conn, "card1", "used-category")
    _insert_tag(conn, "card1", "used-tag")

    conn.execute("INSERT INTO categories (name) VALUES ('orphan-category')")
    conn.execute("INSERT INTO tags (name) VALUES ('orphan-tag')")

    prune_unused_facets(conn)

    category_names = [row["name"] for row in conn.execute("SELECT name FROM categories").fetchall()]
    tag_names = [row["name"] for row in conn.execute("SELECT name FROM tags").fetchall()]

    assert "used-category" in category_names
    assert "orphan-category" not in category_names
    assert "used-tag" in tag_names
    assert "orphan-tag" not in tag_names


def test_build_fts_query_strips_syntax_and_wraps_tokens() -> None:
    assert (
        build_fts_query('hello "world" test:ing (foo) -bar')
        == '"hello"* AND "world"* AND "testing"* AND "foo"* AND "bar"*'
    )
    assert build_fts_query("   ") == ""
    assert build_fts_query("") == ""
