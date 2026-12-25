from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.db import current_settings, get_connection
from app.services.media_service import get_media_item, register_media, save_image_and_thumb
from app.services.ocr_service import run_ocr_job

logger = logging.getLogger(__name__)

FILENAME_RE = re.compile(r"^[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp|gif)$")

router = APIRouter(tags=["media"])


def _with_urls(item: dict[str, Any]) -> dict[str, Any]:
    item = dict(item)
    item["url"] = f"/media/{item['filename']}"
    item["thumb_url"] = f"/media/thumbs/{item['thumb_filename']}"
    return item


@router.post("/api/media", response_model=dict[str, Any], status_code=201)
async def upload_media(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    card_id: str | None = Form(default=None),
) -> dict[str, Any]:
    settings = current_settings()
    settings.ensure_data_dirs()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail="file_too_large")

    if card_id is not None:
        with get_connection() as conn:
            exists = conn.execute("SELECT 1 FROM cards WHERE id = ?", (card_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="card_not_found")

    mime = file.content_type or "application/octet-stream"
    try:
        media_id, filename, thumb_filename = save_image_and_thumb(settings, content, mime)
    except ValueError as exc:
        if str(exc) == "unsupported_mime":
            raise HTTPException(status_code=415, detail="unsupported_mime") from exc
        if str(exc) == "file_too_large":
            raise HTTPException(status_code=413, detail="file_too_large") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with get_connection() as conn:
        media_item = register_media(
            conn,
            media_id,
            card_id,
            filename,
            thumb_filename,
            mime,
            len(content),
        )
        conn.commit()

    background_tasks.add_task(run_ocr_job, settings.db_path, settings.media_dir, media_id)
    return _with_urls(media_item)


@router.post("/api/media/{media_id}/retry-ocr", response_model=dict[str, Any])
def retry_ocr(media_id: str, background_tasks: BackgroundTasks) -> dict[str, Any]:
    settings = current_settings()
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM media WHERE id = ?", (media_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="media_not_found")
        conn.execute(
            "UPDATE media SET ocr_status = 'pending', ocr_error = NULL WHERE id = ?",
            (media_id,),
        )
        conn.commit()

    run_ocr_job(settings.db_path, settings.media_dir, media_id)

    with get_connection() as conn:
        updated = get_media_item(conn, media_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="media_not_found")
    return _with_urls(updated)


def _safe_file(directory: Path, filename: str) -> Path:
    if not FILENAME_RE.match(filename):
        raise HTTPException(status_code=400, detail="invalid_filename")
    base = directory.resolve()
    path = (base / filename).resolve()
    if base != path.parent:
        raise HTTPException(status_code=400, detail="path_traversal")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="media_not_found")
    return path


@router.get("/media/thumbs/{filename}")
def get_media_thumb(filename: str) -> FileResponse:
    return FileResponse(_safe_file(current_settings().thumbs_dir, filename))


@router.get("/media/{filename}")
def get_media_file(filename: str) -> FileResponse:
    return FileResponse(_safe_file(current_settings().media_dir, filename))
