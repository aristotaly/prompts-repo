# Phase 06: Media Router & Card Save/Delete Media Cleanup
**Tier: FREE_128B**

## Goal
Expose `POST /api/media`, `POST /api/media/{id}/retry-ocr`, `GET /media/{filename}`, and `GET /media/thumbs/{filename}` with path-traversal protection, wire orphan/file cleanup into card `PATCH` and `DELETE`, and purge abandoned unattached uploads older than `UNATTACHED_MEDIA_TTL_HOURS` on startup and during card save/delete cleanup.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Section 3 (`/api/media*`, `/media/*` parameter locations: multipart `file` + optional form `card_id`).
- `backend/app/services/media_service.py` — Save, attach/cleanup, collect, unlink helpers.
- `backend/app/services/ocr_service.py` — `run_ocr_job`.
- `backend/app/routers/cards.py` — `PATCH /api/cards/{id}` and `DELETE /api/cards/{id}`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/routers/media.py` — Media upload, retry OCR, and safe static serving endpoints.
- MODIFY `backend/app/routers/cards.py` — Call `attach_and_cleanup_card_media` on `PATCH` (when `body_html` updated) and `collect_card_media_files` + post-commit `unlink_media_files` on `DELETE`.
- MODIFY `backend/app/main.py` — Register `media.router`; run stale unattached media cleanup at startup.
- CREATE `backend/tests/test_media_api.py` — Integration tests for upload (201/413/415), traversal block, retry-ocr, OCR search, orphan cleanup purging DB/files/FTS5, stale unattached media cleanup, and card delete purging DB/files/FTS5.

## Do Not Touch (Guardrails)
- Do not add link fetching or backup endpoints in this phase.
- Do not delete media files on disk before the DB transaction commits.

## Implementation Steps
1. In `backend/app/routers/media.py`, implement `POST /api/media` (201): accept `file: UploadFile = File(...)` and `card_id: str | None = Form(default=None)`. If `card_id` is given, verify card exists (404). Read bytes (cap read at `max_bytes + 1` to avoid unbounded RAM), call `save_image_and_thumb` (map `unsupported_mime`→415, `file_too_large`→413), insert `media` row (`ocr_status='pending'`), queue `background_tasks.add_task(run_ocr_job, settings.db_path, settings.media_dir, media_id)`, return `MediaItem`.
2. Implement `POST /api/media/{id}/retry-ocr` (200 or 404): reset `ocr_status='pending'`, `ocr_error=None`, queue `run_ocr_job`, return updated `MediaItem`.
3. Implement `GET /media/{filename}` and `GET /media/thumbs/{filename}`: validate `filename` matches `^[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp|gif)$` (reject invalid/traversal names with 400), resolve path inside target directory, return `FileResponse` (or 404).
4. In `backend/app/routers/cards.py`:
   - In `PATCH /api/cards/{id}`: when `"body_html"` is in `payload.model_fields_set`, call `orphans = attach_and_cleanup_card_media(conn, id, clean_html)` **before** `rebuild_card_fts(conn, id)` (so removed images' OCR text is purged from `cards_fts`), commit, then call `unlink_media_files(settings, orphans)`.
   - In `DELETE /api/cards/{id}`: call `files_to_delete = collect_card_media_files(conn, id)` before deleting `cards_fts`, `cards`, and unused facets; commit; then call `unlink_media_files(settings, files_to_delete)`.
5. Register `media.router` in `backend/app/main.py` (ensure `/media/*` routes register before any SPA catch-all). In app startup/lifespan after `init_db`: call `stale = cleanup_stale_unattached_media(conn, settings)`, commit, then `unlink_media_files(settings, stale)`. Also run the same stale cleanup inside the existing `PATCH` (save) and `DELETE` cleanup paths of `cards.py`, merging its pairs into the post-commit unlink list.
6. Write `backend/tests/test_media_api.py` covering: upload 201 + thumb accessible, 415 bad MIME, 413 oversized payload, `GET /media/..%2Flibrary.db` returns 400/404, retry-ocr updates status and FTS5, removing `<img data-media-id>` on PATCH deletes DB row + disk files + OCR text from FTS5 search, uploading without `card_id` then backdating `created_at` to 25h ago and restarting the app (new `TestClient`) removes that row + original + thumb while a freshly uploaded unattached file remains, `DELETE /api/cards/{id}` deletes original + thumb files + FTS5 hit.

## Acceptance Criteria
- [ ] `POST /api/media` accepts multipart `file` + optional form `card_id` and returns `MediaItem` (201).
- [ ] Path traversal attempts against `/media/*` are rejected (400/404).
- [ ] Removing an inline image on `PATCH` deletes DB row, disk files, and stale OCR text from `cards_fts`.
- [ ] Unattached media older than 24h is purged on startup and card save/delete; unattached media younger than 24h is kept.
- [ ] `DELETE /api/cards/{id}` deletes disk files, cascades DB rows, removes `cards_fts`, and prunes unused facets.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
