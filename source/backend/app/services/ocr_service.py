import logging
import sqlite3
from pathlib import Path

import pytesseract
from PIL import Image
from pytesseract import TesseractNotFoundError

from app.fts import rebuild_card_fts

logger = logging.getLogger(__name__)


def run_ocr_job(db_path: Path, media_dir: Path, media_id: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT filename, card_id FROM media WHERE id = ?", (media_id,)
        ).fetchone()
        if row is None:
            return

        filename = row["filename"]
        card_id = row["card_id"]

        try:
            image = Image.open(media_dir / filename)
            text = pytesseract.image_to_string(image, lang="eng+heb")
            conn.execute(
                "UPDATE media SET ocr_status = 'done', ocr_text = ?, ocr_error = NULL WHERE id = ?",
                (text.strip(), media_id),
            )
        except TesseractNotFoundError as exc:
            conn.execute(
                "UPDATE media SET ocr_status = 'failed', ocr_error = ? WHERE id = ?",
                (f"{type(exc).__name__}: {exc}"[:500], media_id),
            )
        except Exception as exc:  # noqa: BLE001 - never crash the job worker
            conn.execute(
                "UPDATE media SET ocr_status = 'failed', ocr_error = ? WHERE id = ?",
                (str(exc)[:500], media_id),
            )

        if card_id is not None:
            rebuild_card_fts(conn, card_id)

        conn.commit()
    finally:
        conn.close()
