import io
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytesseract
import pytest
from PIL import Image

from app.config import Settings
from app.services.media_service import (
    ALLOWED_MIME_TO_EXT,
    attach_and_cleanup_card_media,
    cleanup_stale_unattached_media,
    collect_card_media_files,
    extract_media_ids,
    save_image_and_thumb,
    unlink_media_files,
)
from app.services.ocr_service import run_ocr_job


def _make_png_bytes(size=(600, 400), color="red"):
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_webp_bytes(size=(1000, 800)):
    img = Image.new("RGB", size, "blue")
    buf = io.BytesIO()
    img.save(buf, format="WEBP")
    return buf.getvalue()


def _make_gif_bytes(size=(300, 300)):
    img = Image.new("P", size, 1)
    buf = io.BytesIO()
    img.save(buf, format="GIF")
    return buf.getvalue()


def _make_jpeg_bytes(size=(500, 500)):
    img = Image.new("RGB", size, "green")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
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
        )
        """
    )
    conn.commit()


def _now_iso(hours_offset: float = 0.0) -> str:
    dt = datetime.now(UTC) + timedelta(hours=hours_offset)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def tmp_settings(tmp_path: Path) -> Settings:
    settings = Settings(data_dir=tmp_path)
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    settings.thumbs_dir.mkdir(parents=True, exist_ok=True)
    return settings


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    db = tmp_path / "library.db"
    c = sqlite3.connect(str(db))
    _init_db(c)
    yield c
    c.close()


class TestSaveImageAndThumb:
    def test_allowed_mime_mapping(self) -> None:
        assert ALLOWED_MIME_TO_EXT == {
            "image/png": "png",
            "image/jpeg": "jpg",
            "image/webp": "webp",
            "image/gif": "gif",
        }

    def test_png_saves_original_and_webp_thumb(self, tmp_settings, conn) -> None:
        content = _make_png_bytes((600, 400))
        media_id, filename, thumb_filename = save_image_and_thumb(
            tmp_settings, content, "image/png"
        )

        assert filename == f"{media_id}.png"
        assert thumb_filename == f"{media_id}.webp"

        original_path = tmp_settings.media_dir / filename
        thumb_path = tmp_settings.thumbs_dir / thumb_filename
        assert original_path.exists()
        assert thumb_path.exists()

        with Image.open(thumb_path) as thumb:
            assert thumb.format == "WEBP"
            assert thumb.width <= 480
            assert thumb.height <= 480

    def test_webp_downscales_to_max_480_width(self, tmp_settings) -> None:
        content = _make_webp_bytes((1000, 800))
        media_id, _, thumb_filename = save_image_and_thumb(tmp_settings, content, "image/webp")
        thumb_path = tmp_settings.thumbs_dir / thumb_filename
        with Image.open(thumb_path) as thumb:
            assert thumb.format == "WEBP"
            assert thumb.width <= 480

    def test_gif_supported(self, tmp_settings) -> None:
        content = _make_gif_bytes()
        media_id, filename, thumb_filename = save_image_and_thumb(
            tmp_settings, content, "image/gif"
        )
        assert filename.endswith(".gif")
        assert thumb_filename.endswith(".webp")

    def test_unsupported_mime_raises(self, tmp_settings) -> None:
        with pytest.raises(ValueError, match="unsupported_mime"):
            save_image_and_thumb(tmp_settings, b"not an image", "image/tiff")

    def test_text_mime_raises(self, tmp_settings) -> None:
        with pytest.raises(ValueError, match="unsupported_mime"):
            save_image_and_thumb(tmp_settings, b"hello", "text/plain")

    def test_file_too_large_raises(self, tmp_settings) -> None:
        big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (tmp_settings.max_upload_mb * 1024 * 1024 + 1)
        with pytest.raises(ValueError, match="file_too_large"):
            save_image_and_thumb(tmp_settings, big, "image/png")

    def test_invalid_image_bytes_raises(self, tmp_settings) -> None:
        with pytest.raises(ValueError):
            save_image_and_thumb(tmp_settings, b"not really an image", "image/png")


class TestExtractMediaIds:
    def test_extracts_data_media_id(self) -> None:
        html = '<img data-media-id="abc"><img data-media-id="def"><img src="x.png">'
        assert extract_media_ids(html) == {"abc", "def"}

    def test_empty_html(self) -> None:
        assert extract_media_ids("") == set()
        assert extract_media_ids("<p>no images</p>") == set()


class TestAttachAndCleanupCardMedia:
    def test_attaches_null_rows_and_deletes_orphans(self, conn, tmp_settings) -> None:
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, NULL, ?, ?, 'image/png', 100, ?)",
            ("m1", "orig1.png", "orig1.webp", _now_iso()),
        )
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, NULL, ?, ?, 'image/png', 100, ?)",
            ("m2", "orig2.png", "orig2.webp", _now_iso()),
        )
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, 'other-card', ?, ?, 'image/png', 100, ?)",
            ("m3", "attached.png", "attached.webp", _now_iso()),
        )
        conn.commit()

        html = '<img data-media-id="m1">'
        orphans = attach_and_cleanup_card_media(conn, "card-1", html)

        # m1 attached; m2 stays unattached; m3 untouched (other card)
        row = conn.execute("SELECT card_id FROM media WHERE id = 'm1'").fetchone()
        assert row[0] == "card-1"
        row = conn.execute("SELECT card_id FROM media WHERE id = 'm2'").fetchone()
        assert row[0] is None
        row = conn.execute("SELECT card_id FROM media WHERE id = 'm3'").fetchone()
        assert row[0] == "other-card"

        # No card-1 media rows remain unreferenced -> orphan list empty
        assert orphans == []

    def test_returns_orphan_pairs_for_removed_references(self, conn) -> None:
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, 'card-1', ?, ?, 'image/png', 100, ?)",
            ("m1", "keep.png", "keep.webp", _now_iso()),
        )
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, 'card-1', ?, ?, 'image/png', 100, ?)",
            ("m2", "remove.png", "remove.webp", _now_iso()),
        )
        conn.commit()

        html = '<img data-media-id="m1">'
        orphans = attach_and_cleanup_card_media(conn, "card-1", html)

        assert orphans == [("remove.png", "remove.webp")]
        assert conn.execute("SELECT COUNT(*) FROM media WHERE id = 'm2'").fetchone()[0] == 0


class TestCollectAndUnlink:
    def test_collect_card_media_files(self, conn) -> None:
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, 'card-1', ?, ?, 'image/png', 100, ?)",
            ("m1", "a.png", "a.webp", _now_iso()),
        )
        conn.commit()
        assert collect_card_media_files(conn, "card-1") == [("a.png", "a.webp")]
        assert collect_card_media_files(conn, "card-2") == []

    def test_unlink_media_files_ignores_missing(self, tmp_settings) -> None:
        unlink_media_files(tmp_settings, [("missing.png", "missing.webp")])


class TestCleanupStaleUnattachedMedia:
    def test_deletes_stale_unattached_and_preserves_fresh(self, conn, tmp_settings) -> None:
        # stale unattached (25h ago)
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, NULL, ?, ?, 'image/png', 100, ?)",
            ("stale", "stale.png", "stale.webp", _now_iso(-25)),
        )
        # fresh unattached (1h ago)
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, NULL, ?, ?, 'image/png', 100, ?)",
            ("fresh", "fresh.png", "fresh.webp", _now_iso(-1)),
        )
        # stale but attached to a card - must be preserved
        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, created_at) VALUES (?, 'card-x', ?, ?, 'image/png', 100, ?)",
            ("stale_attached", "sa.png", "sa.webp", _now_iso(-25)),
        )
        conn.commit()

        pairs = cleanup_stale_unattached_media(conn, tmp_settings)

        assert ("stale.png", "stale.webp") in pairs
        assert conn.execute("SELECT COUNT(*) FROM media WHERE id = 'stale'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM media WHERE id = 'fresh'").fetchone()[0] == 1
        assert (
            conn.execute("SELECT COUNT(*) FROM media WHERE id = 'stale_attached'").fetchone()[0]
            == 1
        )


class TestOCRService:
    def test_ocr_done_updates_row_and_fts(self, tmp_path, conn) -> None:
        db_path = tmp_path / "library.db"
        media_dir = tmp_path / "media"
        media_dir.mkdir()
        img = Image.new("RGB", (100, 100), "white")
        img.save(media_dir / "ocr.png")

        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, ocr_status, ocr_text, created_at) VALUES (?, 'card-1', 'ocr.png', 'ocr.webp', 'image/png', 100, 'pending', '', ?)",
            ("ocr-1", _now_iso()),
        )
        conn.execute("CREATE TABLE IF NOT EXISTS cards (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO cards (id) VALUES ('card-1')")
        conn.commit()

        fake_text = "שלום world"
        with (
            patch.object(pytesseract, "image_to_string", return_value=fake_text),
            patch("app.services.ocr_service.rebuild_card_fts") as mock_rebuild,
        ):
            run_ocr_job(db_path, media_dir, "ocr-1")

        row = conn.execute(
            "SELECT ocr_status, ocr_text, ocr_error FROM media WHERE id = 'ocr-1'"
        ).fetchone()
        assert row[0] == "done"
        assert row[1] == fake_text.strip()
        assert row[2] is None
        mock_rebuild.assert_called_once()
        args, _ = mock_rebuild.call_args
        assert isinstance(args[0], sqlite3.Connection)  # run_ocr_job opens its own connection to db_path
        assert args[1] == "card-1"

    def test_missing_tesseract_sets_failed_without_crash(self, tmp_path, conn) -> None:
        db_path = tmp_path / "library.db"
        media_dir = tmp_path / "media"
        media_dir.mkdir()
        img = Image.new("RGB", (100, 100), "white")
        img.save(media_dir / "ocr2.png")

        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, ocr_status, ocr_text, created_at) VALUES (?, NULL, 'ocr2.png', 'ocr2.webp', 'image/png', 100, 'pending', '', ?)",
            ("ocr-2", _now_iso()),
        )
        conn.commit()

        with patch.object(
            pytesseract, "image_to_string", side_effect=pytesseract.TesseractNotFoundError()
        ):
            run_ocr_job(db_path, media_dir, "ocr-2")

        row = conn.execute("SELECT ocr_status, ocr_error FROM media WHERE id = 'ocr-2'").fetchone()
        assert row[0] == "failed"
        assert row[1] is not None and "TesseractNotFoundError" in row[1]

    def test_generic_exception_sets_failed(self, tmp_path, conn) -> None:
        db_path = tmp_path / "library.db"
        media_dir = tmp_path / "media"
        media_dir.mkdir()
        img = Image.new("RGB", (100, 100), "white")
        img.save(media_dir / "ocr3.png")

        conn.execute(
            "INSERT INTO media (id, card_id, filename, thumb_filename, mime_type, size_bytes, ocr_status, ocr_text, created_at) VALUES (?, NULL, 'ocr3.png', 'ocr3.webp', 'image/png', 100, 'pending', '', ?)",
            ("ocr-3", _now_iso()),
        )
        conn.commit()

        with patch.object(pytesseract, "image_to_string", side_effect=RuntimeError("boom")):
            run_ocr_job(db_path, media_dir, "ocr-3")

        row = conn.execute("SELECT ocr_status, ocr_error FROM media WHERE id = 'ocr-3'").fetchone()
        assert row[0] == "failed"
        assert row[1] == "boom"
