# Phase 05: Media Storage, WebP Thumbnails & Async OCR Services
**Tier: FREE_128B**

## Goal
Implement validated image persistence (<=15 MB, PNG/JPEG/WebP/GIF), 480px WebP thumbnail generation (`O3`), orphan media cleanup helpers, age-based cleanup of abandoned unattached uploads, and non-blocking Tesseract `eng+heb` OCR job service.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Section 1 (`media` table).
- `backend/app/config.py` — `Settings` (`media_dir`, `thumbs_dir`, `max_upload_mb`).
- `backend/app/db.py` — `get_connection`.
- `backend/app/fts.py` — `rebuild_card_fts`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/services/media_service.py` — MIME/size check, save original + WebP thumb, `extract_media_ids(body_html)`, `attach_and_cleanup_card_media(conn, card_id, body_html)`, `collect_card_media_files(conn, card_id)`, `unlink_media_files(settings, file_pairs)`, `cleanup_stale_unattached_media(conn, settings) -> list[tuple[str, str]]`.
- CREATE `backend/app/services/ocr_service.py` — `run_ocr_job(db_path: Path, media_dir: Path, media_id: str) -> None`.
- CREATE `backend/tests/test_media_services.py` — Unit tests for validation, WebP thumbnails, OCR success + Tesseract-missing failure, orphan cleanup, and stale unattached media cleanup.

## Do Not Touch (Guardrails)
- Do not modify routers or `main.py` in this phase (Phase 06 wires them).
- Do not raise unhandled exceptions when Tesseract binary is absent.

## Implementation Steps
1. In `backend/app/services/media_service.py`, define `ALLOWED_MIME_TO_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}`.
2. Implement `save_image_and_thumb(settings, content: bytes, mime_type: str) -> tuple[str, str, str]`: reject unsupported MIME with `ValueError("unsupported_mime")` (mapped to HTTP 415 later) and size `> settings.max_upload_mb * 1024 * 1024` with `ValueError("file_too_large")` (HTTP 413). Verify image bytes with Pillow (`Image.open`), save original to `media_dir / f"{media_id}.{ext}"`, generate aspect-preserving max-480px-wide WebP thumbnail at `thumbs_dir / f"{media_id}.webp"` (`convert("RGB")` for modes like `P`/`CMYK`; preserve alpha for `RGBA`), return `(media_id, filename, thumb_filename)`.
3. Implement `extract_media_ids(body_html: str) -> set[str]` using BeautifulSoup selecting `img[data-media-id]`.
4. Implement `attach_and_cleanup_card_media(conn, card_id: str, body_html: str) -> list[tuple[str, str]]`: attach referenced media rows where `card_id IS NULL` to this `card_id`, collect `(filename, thumb_filename)` for rows belonging to `card_id` whose `id` is NOT in referenced set, delete those orphan `media` rows, and return collected file pairs (caller unlinks AFTER DB commit).
5. Implement `collect_card_media_files(conn, card_id)` and `unlink_media_files(settings, file_pairs)` (ignore `FileNotFoundError`).
6. Implement `cleanup_stale_unattached_media(conn, settings)`: `cutoff = (datetime.now(timezone.utc) - timedelta(hours=settings.unattached_media_ttl_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")`; select `id, filename, thumb_filename` from `media` where `card_id IS NULL AND created_at < cutoff`; delete those `media` rows; return their `(filename, thumb_filename)` pairs (caller unlinks AFTER commit). Rows with `card_id IS NOT NULL` are never touched.
7. In `backend/app/services/ocr_service.py`, implement `run_ocr_job(db_path, media_dir, media_id)`: look up `media` row (`filename`, `card_id`); run `pytesseract.image_to_string(Image.open(media_dir / filename), lang="eng+heb")`. On success set `ocr_status='done'`, `ocr_text=text.strip()`, `ocr_error=None`; on `TesseractNotFoundError` or any `Exception` set `ocr_status='failed'`, `ocr_error=str(exc)[:500]`. If `card_id` is not None, call `rebuild_card_fts(conn, card_id)` inside the same transaction and commit.
8. Write `backend/tests/test_media_services.py` using Pillow-generated in-memory PNG/GIF bytes and monkeypatched `pytesseract` covering MIME/size errors, WebP width `<= 480`, OCR done + FTS update, missing Tesseract sets `ocr_status='failed'`, and orphan cleanup attaches `card_id IS NULL` while deleting removed rows, and `cleanup_stale_unattached_media` with default 24h TTL deletes a `card_id IS NULL` row with `created_at` 25h ago (returned pair unlinks original + thumb) while preserving a `card_id IS NULL` row created 1h ago and any 25h-old row attached to a card.

## Acceptance Criteria
- [ ] Valid PNG/JPEG/WebP/GIF saves original + `<=480px` WebP thumbnail.
- [ ] Unsupported MIME raises `unsupported_mime`; >15 MB raises `file_too_large`.
- [ ] Missing Tesseract sets `ocr_status='failed'` without crashing.
- [ ] Stale unattached media (>24h) is removed from DB and disk; fresh unattached media (<24h) is preserved.
- [ ] `attach_and_cleanup_card_media` returns orphan pairs and leaves unattached rows belonging to no card untouched unless referenced.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
