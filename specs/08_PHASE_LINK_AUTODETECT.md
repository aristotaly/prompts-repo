# Phase 08: Automatic URL Detection on Card Save
**Tier: FREE_128B**

## Goal
Automatically detect new `http(s)://` URLs embedded inside a card's `body_text` on `POST /api/cards` and `PATCH /api/cards/{id}`, deduplicate against existing card links, and queue async extraction.

## Context to Read (Batch in 1 Turn)
- `backend/app/routers/cards.py` — `create_card` (`POST`) and `update_card` (`PATCH`).
- `backend/app/services/link_service.py` — `extract_urls_from_text`, `extract_link_job`.

## Files to Create / Modify (Max 4)
- MODIFY `backend/app/routers/cards.py` — Add `BackgroundTasks` parameter to `POST /api/cards` and `PATCH /api/cards/{id}`; add and call `queue_detected_links`.
- CREATE `backend/tests/test_link_autodetect.py` — Tests verifying auto-detection, deduplication across repeated edits, trailing punctuation trimming, and FTS5 indexing.

## Do Not Touch (Guardrails)
- Do not modify `link_service.py`, `media.py`, or `links.py`.
- Do not delete manually added `card_links` when a URL is removed from `body_text`.
- Do not block card creation/save on external HTTP latency.

## Implementation Steps
1. In `backend/app/routers/cards.py`, add helper `queue_detected_links(conn, background_tasks, settings, card_id, body_text) -> None`:
   - Call `extract_urls_from_text(body_text)`.
   - Strip trailing sentence punctuation (`.,;:)`) from each candidate URL and drop duplicates within the same batch.
   - Fetch existing URLs with `SELECT url FROM card_links WHERE card_id = ?`.
2. For each new URL not in the existing set:
   - Generate UUIDv4 `link_id` and timestamp `utc_now_iso()`.
   - Insert into `card_links` with `source='auto'`, `status='pending'`.
   - Queue `background_tasks.add_task(extract_link_job, settings.db_path, settings.link_timeout_sec, link_id)`.
3. Call `queue_detected_links` in:
   - `POST /api/cards` immediately after inserting the card and committing/before returning `load_card_detail`.
   - `PATCH /api/cards/{id}` only when `"body_html"` is in `payload.model_fields_set`.
4. Commit the inserted `card_links` rows before returning `load_card_detail(conn, card_id)` so newly detected links appear immediately in `CardDetail.links` with `status='pending'`.
5. Write `backend/tests/test_link_autodetect.py` monkeypatching `fetch_url_safely`:
   - Creating a card with `"See https://example.com/docs."` stores `https://example.com/docs` (`source='auto'`).
   - Patching the same body twice keeps link count at 1.
   - Extracted text becomes searchable via `GET /api/cards?q=...`.
   - Manual links are preserved when `body_html` is replaced with empty text.

## Acceptance Criteria
- [ ] Creating or updating a card with a new `http(s)://` URL returns the auto-detected link in `CardDetail.links`.
- [ ] Repeated saves of the same URL do not create duplicate `card_links` rows.
- [ ] Trailing punctuation is stripped cleanly from detected URLs.
- [ ] Auto-detected links respect the same SSRF and timeout guardrails via `extract_link_job`.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
