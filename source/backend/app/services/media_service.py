import io
import logging
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.config import Settings

logger = logging.getLogger(__name__)

ALLOWED_MIME_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


def generate_media_id() -> str:
    return uuid.uuid4().hex


def save_image_and_thumb(
    settings: Settings, content: bytes, mime_type: str
) -> tuple[str, str, str]:
    """Validate, save original + 480px WebP thumbnail.

    Returns (media_id, filename, thumb_filename).
    """
    ext = ALLOWED_MIME_TO_EXT.get(mime_type)
    if ext is None:
        raise ValueError("unsupported_mime")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ValueError("file_too_large")

    try:
        img = Image.open(io.BytesIO(content))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("invalid_image") from exc

    media_id = generate_media_id()
    filename = f"{media_id}.{ext}"
    thumb_filename = f"{media_id}.webp"

    settings.media_dir.mkdir(parents=True, exist_ok=True)
    settings.thumbs_dir.mkdir(parents=True, exist_ok=True)

    original_path = settings.media_dir / filename
    thumb_path = settings.thumbs_dir / thumb_filename

    try:
        with open(original_path, "wb") as f:
            f.write(content)
    except OSError as exc:
        raise RuntimeError(f"Failed to write original file: {exc}") from exc

    try:
        thumb = Image.open(io.BytesIO(content))
        mode = thumb.mode
        if mode in ("P", "CMYK"):
            thumb = thumb.convert("RGB")
        elif mode == "RGBA":
            thumb = thumb.convert("RGBA")
        else:
            thumb = thumb.convert("RGB")

        thumb.thumbnail((480, 480), Image.Resampling.LANCZOS)
        thumb.save(thumb_path, "WEBP")
    except OSError as exc:
        raise RuntimeError(f"Failed to generate thumbnail: {exc}") from exc

    return media_id, filename, thumb_filename


def extract_media_ids(body_html: str) -> set[str]:
    try:
        from bs4 import BeautifulSoup
    except ImportError as exc:  # pragma: no cover - bs4 is a hard dependency
        raise RuntimeError("beautifulsoup4 is required") from exc

    soup = BeautifulSoup(body_html, "html.parser")
    return {
        img.get("data-media-id")
        for img in soup.select("img[data-media-id]")
        if img.get("data-media-id")
    }


def attach_and_cleanup_card_media(
    conn: sqlite3.Connection, card_id: str, body_html: str
) -> list[tuple[str, str]]:
    referenced = extract_media_ids(body_html)

    # Attach unattached rows referenced by this card.
    rows = conn.execute(
        "SELECT id, filename, thumb_filename, card_id FROM media WHERE card_id IS NULL"
    ).fetchall()
    for media_id, _filename, _thumb_filename, _row_card_id in rows:
        if media_id in referenced:
            conn.execute("UPDATE media SET card_id = ? WHERE id = ?", (card_id, media_id))

    conn.commit()

    # All media currently belonging to this card.
    current_rows = conn.execute(
        "SELECT filename, thumb_filename FROM media WHERE card_id = ?", (card_id,)
    ).fetchall()

    # Filenames that are still referenced in the HTML (attached to any card).
    referenced_filenames: set[tuple[str, str]] = set()
    if referenced:
        placeholders = ",".join("?" for _ in referenced)
        ref_rows = conn.execute(
            f"SELECT filename, thumb_filename FROM media WHERE id IN ({placeholders})",
            tuple(referenced),
        ).fetchall()
        referenced_filenames = {(r[0], r[1]) for r in ref_rows}

    to_delete: list[tuple[str, str]] = []
    for filename, thumb_filename in current_rows:
        if (filename, thumb_filename) not in referenced_filenames:
            to_delete.append((filename, thumb_filename))

    for filename, thumb_filename in to_delete:
        conn.execute(
            "DELETE FROM media WHERE card_id = ? AND filename = ? AND thumb_filename = ?",
            (card_id, filename, thumb_filename),
        )

    conn.commit()
    return to_delete


def collect_card_media_files(conn: sqlite3.Connection, card_id: str) -> list[tuple[str, str]]:
    rows = conn.execute(
        "SELECT filename, thumb_filename FROM media WHERE card_id = ?", (card_id,)
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


def unlink_media_files(settings: Settings, file_pairs: list[tuple[str, str]]) -> None:
    for filename, thumb_filename in file_pairs:
        for directory, name in (
            (settings.media_dir, filename),
            (settings.thumbs_dir, thumb_filename),
        ):
            path = directory / name
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def cleanup_stale_unattached_media(
    conn: sqlite3.Connection, settings: Settings
) -> list[tuple[str, str]]:
    cutoff = (datetime.now(UTC) - timedelta(hours=settings.unattached_media_ttl_hours)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    rows = conn.execute(
        "SELECT filename, thumb_filename FROM media WHERE card_id IS NULL AND created_at < ?",
        (cutoff,),
    ).fetchall()

    pairs = [(r[0], r[1]) for r in rows]

    for filename, thumb_filename in pairs:
        conn.execute(
            "DELETE FROM media WHERE card_id IS NULL AND filename = ? AND thumb_filename = ?",
            (filename, thumb_filename),
        )

    conn.commit()
    return pairs


def register_media(
    conn: sqlite3.Connection,
    media_id: str,
    card_id: str | None,
    filename: str,
    thumb_filename: str,
    mime_type: str,
    size_bytes: int,
) -> dict[str, Any]:
    now = datetime.now(UTC).isoformat()
    conn.execute(
        """
        INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, ocr_status, ocr_text, ocr_error, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pending', '', NULL, ?)
        """,
        (media_id, card_id, filename, thumb_filename, mime_type, size_bytes, now),
    )
    conn.commit()
    return {
        "id": media_id,
        "card_id": card_id,
        "filename": filename,
        "thumb_filename": thumb_filename,
        "mime_type": mime_type,
        "size_bytes": size_bytes,
        "ocr_status": "pending",
        "ocr_text": "",
        "ocr_error": None,
        "created_at": now,
    }


def get_media_item(conn: sqlite3.Connection, media_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT id, card_id, filename, thumb_filename, mime_type, size_bytes, ocr_status, ocr_text, ocr_error, created_at FROM media WHERE id = ?",
        (media_id,),
    ).fetchone()
    if not row:
        return None
    return dict(row)


def attach_media_to_card(conn: sqlite3.Connection, media_id: str, card_id: str) -> None:
    conn.execute("UPDATE media SET card_id = ? WHERE id = ?", (card_id, media_id))
    conn.commit()


def delete_media_record(conn: sqlite3.Connection, media_id: str, settings: Settings) -> bool:
    row = get_media_item(conn, media_id)
    if not row:
        return False

    original_path = settings.media_dir / row["filename"]
    thumb_path = settings.thumbs_dir / row["thumb_filename"]

    conn.execute("DELETE FROM media WHERE id = ?", (media_id,))
    conn.commit()

    for path in (original_path, thumb_path):
        try:
            if path.exists():
                path.unlink()
        except OSError:
            logger.warning("Failed to delete media file %s", path)

    return True
