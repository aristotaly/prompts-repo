from __future__ import annotations

import re
import sqlite3

BM25_WEIGHTS = (0.0, 10.0, 6.0, 5.0, 2.0, 2.0, 1.5)

_FTS_SYNTAX_CHARS = set('"*^():-')
_TOKEN_RE = re.compile(r"\S+")


def delete_card_fts(conn: sqlite3.Connection, card_id: str) -> None:
    conn.execute("DELETE FROM cards_fts WHERE card_id = ?", (card_id,))


def rebuild_card_fts(conn: sqlite3.Connection, card_id: str) -> None:
    delete_card_fts(conn, card_id)

    card = conn.execute(
        "SELECT title, body_text, model, seed, negative_prompt FROM cards WHERE id = ?",
        (card_id,),
    ).fetchone()
    if card is None:
        return

    title, body_text, model, seed, negative_prompt = card

    tags = conn.execute(
        """
        SELECT t.name
        FROM tags t
        JOIN card_tags ct ON ct.tag_id = t.id
        WHERE ct.card_id = ?
        ORDER BY t.name
        """,
        (card_id,),
    ).fetchall()
    tag_text = " ".join(tag[0] for tag in tags)

    categories = conn.execute(
        """
        SELECT c.name
        FROM categories c
        JOIN card_categories cc ON cc.category_id = c.id
        WHERE cc.card_id = ?
        ORDER BY c.name
        """,
        (card_id,),
    ).fetchall()
    category_text = " ".join(category[0] for category in categories)

    ocr_text = " ".join(
        row[0] or ""
        for row in conn.execute(
            "SELECT ocr_text FROM media WHERE card_id = ? AND ocr_text IS NOT NULL",
            (card_id,),
        )
    )

    link_text = " ".join(
        " ".join(part for part in (row[0], row[1], row[2]) if part)
        for row in conn.execute(
            """
            SELECT title, extracted_text, fallback_notes
            FROM card_links
            WHERE card_id = ?
            """,
            (card_id,),
        )
    )

    body_parts = [body_text]
    for value in (model, seed, negative_prompt):
        if value is not None and value.strip():
            body_parts.append(value)
    full_body_text = " ".join(body_parts)

    conn.execute(
        """
        INSERT INTO cards_fts(card_id, title, tags, categories, body_text, ocr_text, link_text)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (card_id, title, tag_text, category_text, full_body_text, ocr_text, link_text),
    )


def prune_unused_facets(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        DELETE FROM categories
        WHERE id NOT IN (SELECT DISTINCT category_id FROM card_categories)
        """
    )
    conn.execute(
        """
        DELETE FROM tags
        WHERE id NOT IN (SELECT DISTINCT tag_id FROM card_tags)
        """
    )


def build_fts_query(raw_q: str) -> str:
    if not raw_q or not raw_q.strip():
        return ""

    cleaned = raw_q.translate(str.maketrans("", "", "".join(_FTS_SYNTAX_CHARS)))
    tokens = _TOKEN_RE.findall(cleaned)
    if not tokens:
        return ""
    return " AND ".join(f'"{token}"*' for token in tokens)


def search_card_ids_with_rank(conn: sqlite3.Connection, raw_q: str) -> dict[str, float]:
    fts_query = build_fts_query(raw_q)
    results: dict[str, float] = {}

    if fts_query:
        try:
            rows = conn.execute(
                """
                SELECT card_id, bm25(cards_fts, 0.0, 10.0, 6.0, 5.0, 2.0, 2.0, 1.5) AS rank
                FROM cards_fts
                WHERE cards_fts MATCH ?
                ORDER BY rank ASC
                """,
                (fts_query,),
            ).fetchall()
            for card_id, rank in rows:
                results[card_id] = float(rank)
        except sqlite3.OperationalError:
            results.clear()

    cleaned_for_like = raw_q.strip()
    if cleaned_for_like:
        like_pattern = f"%{cleaned_for_like}%"
        rows = conn.execute(
            """
            SELECT ft.card_id
            FROM cards_fts ft
            WHERE (
                ft.title || ' ' || ft.tags || ' ' || ft.categories ||
                ' ' || ft.body_text || ' ' || ft.ocr_text || ' ' || ft.link_text
            ) LIKE ? ESCAPE '\\'
            """,
            (like_pattern,),
        ).fetchall()
        for (card_id,) in rows:
            if card_id not in results:
                results[card_id] = 0.0

    return results
