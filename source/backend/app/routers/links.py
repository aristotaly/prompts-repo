from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import get_connection as get_db_connection
from app.fts import rebuild_card_fts
from app.services.link_service import extract_link_job, validate_safe_url

router = APIRouter(prefix="/api", tags=["links"])


class LinkCreate(BaseModel):
    url: str


class LinkUpdate(BaseModel):
    title: str | None = None
    fallback_notes: str | None = None


def _get_link(link_id: str) -> dict:
    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT id, card_id, url, title, extracted_text, fallback_notes,
                   status, error_message, source, created_at, updated_at
            FROM card_links WHERE id = ?
            """,
            (link_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return dict(row)


@router.post("/cards/{card_id}/links", status_code=201)
def create_link_endpoint(card_id: str, payload: LinkCreate) -> dict:
    with get_db_connection() as conn:
        card = conn.execute("SELECT id FROM cards WHERE id = ?", (card_id,)).fetchone()
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found")

    try:
        validate_safe_url(payload.url)
    except ValueError as exc:
        # Unsafe targets are rejected; a DNS failure only means extraction will fail later.
        if not str(exc).startswith("dns_error"):
            raise HTTPException(status_code=400, detail=str(exc))

    link_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()

    with get_db_connection() as conn:
        conn.execute(
            """
            INSERT INTO card_links
                (id, card_id, url, title, extracted_text, fallback_notes,
                 status, error_message, source, created_at, updated_at)
            VALUES (?, ?, ?, '', '', '', 'pending', NULL, 'manual', ?, ?)
            """,
            (link_id, card_id, payload.url, now, now),
        )
        conn.commit()

    threading.Thread(target=extract_link_job, args=(link_id,), daemon=True).start()
    return _get_link(link_id)


@router.patch("/links/{link_id}")
def patch_link(link_id: str, payload: LinkUpdate) -> dict:
    with get_db_connection() as conn:
        row = conn.execute("SELECT id, card_id FROM card_links WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Link not found")
        card_id = row["card_id"]

        updates: list[str] = []
        params: list = []
        if payload.title is not None:
            updates.append("title = ?")
            params.append(payload.title)
        if payload.fallback_notes is not None:
            updates.append("fallback_notes = ?")
            params.append(payload.fallback_notes)

        if updates:
            updates.append("updated_at = ?")
            params.append(datetime.now(UTC).isoformat())
            params.append(link_id)
            conn.execute(f"UPDATE card_links SET {', '.join(updates)} WHERE id = ?", params)
            conn.commit()
            rebuild_card_fts(conn, card_id)

    return _get_link(link_id)


@router.post("/links/{link_id}/refetch")
def refetch_link(link_id: str) -> dict:
    with get_db_connection() as conn:
        row = conn.execute("SELECT id FROM card_links WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Link not found")
        conn.execute(
            "UPDATE card_links SET status = 'pending', error_message = NULL, updated_at = ? WHERE id = ?",
            (datetime.now(UTC).isoformat(), link_id),
        )
        conn.commit()

    threading.Thread(target=extract_link_job, args=(link_id,), daemon=True).start()
    return _get_link(link_id)


@router.delete("/links/{link_id}", status_code=204)
def delete_link_endpoint(link_id: str) -> None:
    with get_db_connection() as conn:
        row = conn.execute("SELECT id, card_id FROM card_links WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Link not found")
        card_id = row["card_id"]
        conn.execute("DELETE FROM card_links WHERE id = ?", (link_id,))
        conn.commit()
        rebuild_card_fts(conn, card_id)
