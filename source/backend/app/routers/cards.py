from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status

from app.db import current_settings

from ..db import get_connection, tx
from ..fts import delete_card_fts, prune_unused_facets, rebuild_card_fts, search_card_ids_with_rank
from ..models import CardDetail, CardListResponse, CardUpdate
from ..sanitizer import sanitize_html
from ..schemas import CardCreate
from ..services.link_service import extract_link_job, extract_urls_from_text
from ..services.media_service import (
    attach_and_cleanup_card_media,
    cleanup_stale_unattached_media,
    collect_card_media_files,
    unlink_media_files,
)

router = APIRouter(prefix="/api/cards", tags=["cards"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _normalize_names(names: Iterable[str] | None) -> list[str]:
    return [n.strip().lower() for n in names or [] if n.strip()]


def _get_or_create_category(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    cur = conn.execute("INSERT INTO categories(name) VALUES (?)", (name,))
    return cur.lastrowid


def _get_or_create_tag(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    cur = conn.execute("INSERT INTO tags(name) VALUES (?)", (name,))
    return cur.lastrowid


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _row_to_detail(conn, row) -> CardDetail:
    card_id = row["id"]
    links = [
        {
            "id": r["id"],
            "card_id": r["card_id"],
            "url": r["url"],
            "title": r["title"],
            "extracted_text": r["extracted_text"],
            "fallback_notes": r["fallback_notes"],
            "status": r["status"],
            "error_message": r["error_message"],
            "source": r["source"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        for r in conn.execute(
            "SELECT * FROM card_links WHERE card_id = ? ORDER BY created_at",
            (card_id,),
        )
    ]
    media = [
        {
            "id": r["id"],
            "card_id": r["card_id"],
            "filename": r["filename"],
            "thumb_filename": r["thumb_filename"],
            "mime_type": r["mime_type"],
            "size_bytes": r["size_bytes"],
            "ocr_status": r["ocr_status"],
            "ocr_text": r["ocr_text"],
            "ocr_error": r["ocr_error"],
            "created_at": r["created_at"],
            "url": f"/media/{r['filename']}",
            "thumb_url": f"/media/thumbs/{r['thumb_filename']}",
        }
        for r in conn.execute(
            "SELECT * FROM media WHERE card_id = ? ORDER BY created_at",
            (card_id,),
        )
    ]
    categories = [
        r["name"]
        for r in conn.execute(
            "SELECT c.name FROM categories c JOIN card_categories cc ON c.id = cc.category_id WHERE cc.card_id = ?",
            (card_id,),
        )
    ]
    tags = [
        r["name"]
        for r in conn.execute(
            "SELECT t.name FROM tags t JOIN card_tags ct ON t.id = ct.tag_id WHERE ct.card_id = ?",
            (card_id,),
        )
    ]
    return CardDetail(
        id=row["id"],
        title=row["title"],
        body_html=row["body_html"],
        body_text=row["body_text"],
        body_preview=row["body_text"][:240],
        card_type=row["card_type"],
        color=row["color"],
        pinned=bool(row["pinned"]),
        favorite=bool(row["favorite"]),
        archived=bool(row["archived"]),
        categories=categories,
        tags=tags,
        thumb_url=media[0]["thumb_url"] if media else None,
        media_count=len(media),
        link_count=len(links),
        model=row["model"],
        seed=row["seed"],
        negative_prompt=row["negative_prompt"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        media=media,
        links=links,
    )


def _row_to_card_summary(conn, row) -> dict:
    detail = _row_to_detail(conn, row).model_dump()
    for key in ("body_html", "media", "links"):
        detail.pop(key, None)
    return detail


def load_card_detail(conn, card_id: str) -> CardDetail:
    row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
    return _row_to_detail(conn, row)


def queue_detected_links(
    conn,
    background_tasks: BackgroundTasks,
    settings,
    card_id: str,
    body_text: str,
) -> None:
    """Auto-detect new URLs in body_text, insert pending card_links, and queue extraction."""
    candidates = extract_urls_from_text(body_text)
    seen_in_batch: set[str] = set()
    cleaned_urls: list[str] = []
    for url in candidates:
        url = url.rstrip(".,;:)")
        if url in seen_in_batch:
            continue
        seen_in_batch.add(url)
        cleaned_urls.append(url)

    existing_rows = conn.execute("SELECT url FROM card_links WHERE card_id = ?", (card_id,))
    existing_urls = {row[0] for row in existing_rows}

    now = _utc_now_iso()
    for url in cleaned_urls:
        if url in existing_urls:
            continue
        link_id = str(uuid4())
        conn.execute(
            """
            INSERT INTO card_links (id, card_id, url, title, extracted_text, fallback_notes, status, error_message, source, created_at, updated_at)
            VALUES (?, ?, ?, '', '', '', 'pending', NULL, 'auto', ?, ?)
            """,
            (link_id, card_id, url, now, now),
        )
        background_tasks.add_task(
            extract_link_job, settings.db_path, settings.link_timeout_sec, link_id
        )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@router.get("", response_model=CardListResponse)
async def list_cards(
    request: Request,
    q: str | None = Query(default=None),
    categories: str | None = Query(default=None),
    tags: str | None = Query(default=None),
    archived: int = Query(default=0),
    favorite: int = Query(default=0),
    date_field: str = Query(default="updated_at"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    sort: str = Query(default="updated_desc"),
):
    with get_connection() as conn:
        where_clauses: list[str] = []
        params: list = []
        if archived not in (0, 1):
            raise HTTPException(status_code=400, detail="archived must be 0 or 1")
        where_clauses.append("archived = ?")
        params.append(archived)
        if favorite not in (0, 1):
            raise HTTPException(status_code=400, detail="favorite must be 0 or 1")
        if "favorite" in request.query_params:
            where_clauses.append("favorite = ?")
            params.append(favorite)

        if q:
            fts_ids = list(search_card_ids_with_rank(conn, q).keys())
            if fts_ids:
                placeholders = ",".join("?" for _ in fts_ids)
                where_clauses.append(f"id IN ({placeholders})")
                params.extend(fts_ids)
            else:
                return {"items": [], "total": 0}

        if categories:
            cat_list = [c.strip() for c in categories.split(",") if c.strip()]
            if cat_list:
                placeholders = ",".join("?" for _ in cat_list)
                where_clauses.append(
                    f"id IN (SELECT card_id FROM card_categories cc JOIN categories c ON c.id = cc.category_id WHERE c.name IN ({placeholders}))"
                )
                params.extend(cat_list)

        if tags:
            tag_list = [t.strip() for t in tags.split(",") if t.strip()]
            if tag_list:
                placeholders = ",".join("?" for _ in tag_list)
                where_clauses.append(
                    f"id IN (SELECT card_id FROM card_tags ct JOIN tags t ON t.id = ct.tag_id WHERE t.name IN ({placeholders}))"
                )
                params.extend(tag_list)

        if date_field not in ("created_at", "updated_at"):
            date_field = "updated_at"
        if date_from:
            where_clauses.append(f"{date_field} >= ?")
            params.append(date_from)
        if date_to:
            where_clauses.append(f"{date_field} <= ?")
            params.append(date_to)

        where_sql = " AND ".join(where_clauses)
        count_sql = f"SELECT COUNT(*) FROM cards WHERE {where_sql}"
        total = conn.execute(count_sql, params).fetchone()[0]

        sort_map = {
            "updated_desc": "updated_at DESC, id DESC",
            "created_desc": "created_at DESC, id DESC",
            "created_asc": "created_at ASC, id ASC",
            "title_asc": "title COLLATE NOCASE ASC, id ASC",
        }
        order_sql = sort_map.get(sort, sort_map["updated_desc"])
        order_params: list = []
        if q and sort == "updated_desc":
            order_sql = f"CASE id {' '.join(f'WHEN ? THEN {i}' for i in range(len(fts_ids)))} END, updated_at DESC"
            order_params = list(fts_ids)

        rows = conn.execute(
            f"SELECT * FROM cards WHERE {where_sql} ORDER BY {order_sql}",
            params + order_params,
        ).fetchall()

        items = [_row_to_card_summary(conn, r) for r in rows]
    return {"items": items, "total": total}


@router.post("", response_model=CardDetail, status_code=status.HTTP_201_CREATED)
async def create_card(
    payload: CardCreate,
    background_tasks: BackgroundTasks,
):
    settings = current_settings()
    now = _utc_now_iso()
    card_id = str(uuid4())
    body_html, body_text = sanitize_html(payload.body_html or "") if payload.body_html else ("", "")
    categories = _normalize_names(payload.categories)
    tags = _normalize_names(payload.tags)

    with tx() as conn:
        conn.execute(
            """
            INSERT INTO cards (id, title, body_html, body_text, card_type, color, pinned, favorite, archived, model, seed, negative_prompt, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                card_id,
                payload.title or "",
                body_html,
                body_text,
                payload.card_type or "general",
                payload.color or "default",
                int(bool(payload.pinned)),
                int(bool(payload.favorite)),
                int(bool(payload.archived)),
                payload.model,
                payload.seed,
                payload.negative_prompt,
                now,
                now,
            ),
        )
        for cat in categories:
            cid = _get_or_create_category(conn, cat)
            conn.execute(
                "INSERT OR IGNORE INTO card_categories(card_id, category_id) VALUES (?, ?)",
                (card_id, cid),
            )
        for tag in tags:
            tid = _get_or_create_tag(conn, tag)
            conn.execute(
                "INSERT OR IGNORE INTO card_tags(card_id, tag_id) VALUES (?, ?)", (card_id, tid)
            )
        attach_and_cleanup_card_media(conn, card_id, body_html)
        rebuild_card_fts(conn, card_id)
        queue_detected_links(conn, background_tasks, settings, card_id, body_text)

    return load_card_detail(get_connection(), card_id)


@router.get("/{card_id}", response_model=CardDetail)
async def get_card(card_id: str):
    with get_connection() as conn:
        return load_card_detail(conn, card_id)


@router.patch("/{card_id}", response_model=CardDetail)
async def update_card(
    card_id: str,
    payload: CardUpdate,
    background_tasks: BackgroundTasks,
):
    settings = current_settings()
    with tx() as conn:
        row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")

        update_fields: dict[str, object] = {}
        if "title" in payload.model_fields_set:
            update_fields["title"] = payload.title or ""
        if "body_html" in payload.model_fields_set:
            clean_html, plain_text = sanitize_html(payload.body_html or "") if payload.body_html else ("", "")
            update_fields["body_html"] = clean_html
            update_fields["body_text"] = plain_text
        if "card_type" in payload.model_fields_set:
            update_fields["card_type"] = payload.card_type or "general"
        if "color" in payload.model_fields_set:
            update_fields["color"] = payload.color or "default"
        if "pinned" in payload.model_fields_set:
            update_fields["pinned"] = int(bool(payload.pinned))
        if "favorite" in payload.model_fields_set:
            update_fields["favorite"] = int(bool(payload.favorite))
        if "archived" in payload.model_fields_set:
            update_fields["archived"] = int(bool(payload.archived))
        if "model" in payload.model_fields_set:
            update_fields["model"] = payload.model or None
        if "seed" in payload.model_fields_set:
            update_fields["seed"] = payload.seed or None
        if "negative_prompt" in payload.model_fields_set:
            update_fields["negative_prompt"] = payload.negative_prompt or None

        if update_fields:
            update_fields["updated_at"] = _utc_now_iso()
            cols = ", ".join(f"{k} = ?" for k in update_fields)
            conn.execute(
                f"UPDATE cards SET {cols} WHERE id = ?",
                list(update_fields.values()) + [card_id],
            )

        # Categories / tags replacement when provided.
        if "categories" in payload.model_fields_set:
            conn.execute("DELETE FROM card_categories WHERE card_id = ?", (card_id,))
            for cat in _normalize_names(payload.categories):
                cid = _get_or_create_category(conn, cat)
                conn.execute(
                    "INSERT OR IGNORE INTO card_categories(card_id, category_id) VALUES (?, ?)",
                    (card_id, cid),
                )
        if "tags" in payload.model_fields_set:
            conn.execute("DELETE FROM card_tags WHERE card_id = ?", (card_id,))
            for tag in _normalize_names(payload.tags):
                tid = _get_or_create_tag(conn, tag)
                conn.execute(
                    "INSERT OR IGNORE INTO card_tags(card_id, tag_id) VALUES (?, ?)", (card_id, tid)
                )

        orphans = attach_and_cleanup_card_media(
            conn, card_id, update_fields.get("body_html", row["body_html"])
        )
        stale = cleanup_stale_unattached_media(conn, settings)
        rebuild_card_fts(conn, card_id)
        prune_unused_facets(conn)

        if "body_html" in payload.model_fields_set:
            queue_detected_links(
                conn,
                background_tasks,
                settings,
                card_id,
                update_fields.get("body_text", row["body_text"]),
            )

    unlink_media_files(settings, list(orphans) + list(stale))
    return load_card_detail(get_connection(), card_id)


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_card(card_id: str):
    settings = current_settings()
    with tx() as conn:
        row = conn.execute("SELECT id FROM cards WHERE id = ?", (card_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
        files_to_delete = collect_card_media_files(conn, card_id)
        delete_card_fts(conn, card_id)
        conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))
        prune_unused_facets(conn)
        stale = cleanup_stale_unattached_media(conn, settings)
    unlink_media_files(settings, list(files_to_delete) + list(stale))
    return None


facets_router = APIRouter(tags=["facets"])


@facets_router.get("/api/facets")
async def get_facets() -> dict:
    with get_connection() as conn:
        categories = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT c.name FROM categories c JOIN card_categories cc ON cc.category_id = c.id "
                "JOIN cards k ON k.id = cc.card_id ORDER BY c.name"
            )
        ]
        tags = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT t.name FROM tags t JOIN card_tags ct ON ct.tag_id = t.id "
                "JOIN cards k ON k.id = ct.card_id ORDER BY t.name"
            )
        ]
    return {"categories": categories, "tags": tags}
