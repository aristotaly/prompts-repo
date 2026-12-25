# Phase 09: Local ZIP Backup & Restore (Export / Import)
**Tier: DEEPSEEK**

## Goal
Implement full local ZIP backup export (`GET /api/export`) and validated restore (`POST /api/import?mode=merge|replace`) covering database rows, media originals, WebP thumbnails, and `cards_fts` rebuild (`R5`).

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Section 3 (`GET /api/export`, `POST /api/import`: query param `mode`, multipart `file`) and `ImportResponse`.
- `backend/app/config.py` — `Settings` (`db_path`, `media_dir`, `thumbs_dir`).
- `backend/app/fts.py` — `rebuild_card_fts`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/services/backup_service.py` — `export_library_zip(settings)`, `validate_zip_archive(zf)`, and `import_library_zip(settings, zip_bytes, mode)`.
- CREATE `backend/app/routers/backup.py` — `GET /api/export` and `POST /api/import`.
- MODIFY `backend/app/main.py` — Register `backup.router`.
- CREATE `backend/tests/test_backup.py` — Round-trip `replace` test, `merge` idempotency test, and zip-slip `../` rejection test.

## Do Not Touch (Guardrails)
- Do not modify existing card, media, or link routers.
- Never wipe the existing DB or media directories in `replace` mode until the uploaded ZIP passes full validation.

## Implementation Steps
1. In `backend/app/services/backup_service.py`, implement `export_library_zip(settings) -> bytes`:
   - Dump `cards` (including `model`, `seed`, `negative_prompt`), `categories`, `card_categories`, `tags`, `card_tags`, `media`, and `card_links` rows to `library.json` (`{"version": 1, ...}`).
   - Write all files from `media_dir` under `media/<filename>` and `thumbs_dir` under `media/thumbs/<filename>` into an in-memory deflated `zipfile.ZipFile`.
2. Implement `validate_zip_archive(zf: zipfile.ZipFile) -> dict`:
   - Require `library.json` in `zf.namelist()` and parse it as JSON object.
   - Check every member path via `PurePosixPath`: reject absolute paths, any `".."` part, and any path that is neither `library.json` nor matching `^media/(thumbs/)?[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp|gif)$`.
   - Raise `ValueError("invalid_backup")` on any violation.
3. Implement `import_library_zip(settings, zip_bytes, mode) -> dict`:
   - Call `validate_zip_archive(zf)` BEFORE any DB or filesystem write.
   - In `replace` mode: delete `cards_fts`, `card_links`, `media`, `card_tags`, `card_categories`, `tags`, `categories`, `cards`, and remove existing image files in `media_dir` + `thumbs_dir`.
   - Insert rows using `INSERT OR REPLACE` (`replace`) or `INSERT OR IGNORE` (`merge`); for `cards` rows missing `model`/`seed`/`negative_prompt` keys (older backups), insert `NULL`, write validated media/thumb files to disk, call `rebuild_card_fts(conn, card["id"])` for every imported card, commit, return `ImportResponse` counts.
4. In `backend/app/routers/backup.py`, define:
   - `GET /api/export`: returns `application/zip` with header `Content-Disposition: attachment; filename="library_backup.zip"`.
   - `POST /api/import`: accepts `mode: ImportMode = Query(default="merge")` and `file: UploadFile = File(...)`; map `invalid_backup` / `zipfile.BadZipFile` / `json.JSONDecodeError` to HTTP 400.
   - Register `backup.router` in `backend/app/main.py`.
5. Write `backend/tests/test_backup.py`: export -> wipe DB + media -> `import?mode=replace` restores cards (with `model`, `seed`, `negative_prompt`), originals, thumbs, links, and FTS5 search; a backup whose cards lack these 3 keys imports with `null` values; `import?mode=merge` twice is idempotent; ZIP with `../evil.txt` returns 400 leaving existing DB untouched.

## Acceptance Criteria
- [ ] `GET /api/export` returns valid ZIP containing `library.json`, `media/*`, and `media/thumbs/*`.
- [ ] `POST /api/import?mode=replace` restores full library and FTS5 searchability after wipe.
- [ ] Zip-slip entries (`../`) return HTTP 400 without modifying existing DB or media files.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
