# Phase 04: Cards & Facets REST Router
**Tier: FREE_128B**

## Goal
Implement `GET/POST /api/cards`, `GET/PATCH/DELETE /api/cards/{id}`, and `GET /api/facets` with full filtering, sorting, pinned-first ordering, `cards_fts` cleanup on delete, and unused-facet pruning.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Sections 2 & 3 (`/api/cards*`, `/api/facets`).
- `backend/app/schemas.py` — `CardCreate`, `CardUpdate`, `CardSummary`, `CardDetail`, `CardListResponse`, `FacetsResponse`.
- `backend/app/fts.py` — `rebuild_card_fts`, `delete_card_fts`, `prune_unused_facets`, `search_card_ids_with_rank`.
- `backend/app/sanitizer.py` — `sanitize_html`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/routers/cards.py` — Router + helpers `load_card_detail(conn, card_id)` and `sync_card_facets(conn, card_id, categories, tags)`.
- MODIFY `backend/app/main.py` — Register `cards.router`.
- CREATE `backend/tests/test_cards.py` — End-to-end API tests for CRUD, DTO shapes, filters, dates, sorting, bilingual search, archive toggle, and delete cleanup.

## Do Not Touch (Guardrails)
- Do not add media upload, Tesseract OCR, or link HTTP fetching in this phase.
- Do not duplicate FTS SQL inside `cards.py`; always call helpers in `backend/app/fts.py`.

## Implementation Steps
1. In `backend/app/routers/cards.py`, create `sync_card_facets(conn, card_id, categories, tags)`: normalize names (`strip()`, dedupe, skip empty), replace `card_categories` / `card_tags` rows for `card_id`, upsert `categories`/`tags`, and call `prune_unused_facets(conn)`.
2. Create `load_card_summary_fields(conn, card_id)` and `load_card_detail(conn, card_id)` returning exact `CardSummary` / `CardDetail` shapes from `docs/SPEC_API.md` (including `model`, `seed`, `negative_prompt`; `body_preview = body_text[:240]`, `thumb_url = f"/media/thumbs/{first_thumb}"` or `None`, `media_count`, `link_count`, `url = f"/media/{filename}"`).
3. Implement `POST /api/cards` (201): generate UUIDv4, run `sanitize_html(payload.body_html)`, insert `cards` row (including optional `model`, `seed`, `negative_prompt`), call `sync_card_facets`, call `rebuild_card_fts(conn, card_id)`, commit, return `CardDetail`.
4. Implement `GET /api/cards/{id}` (200 or 404) returning `CardDetail`.
5. Implement `PATCH /api/cards/{id}` (200 or 404): update only provided fields (`model_fields_set`; for `model`/`seed`/`negative_prompt`, `null` clears to `NULL`), sanitize `body_html` and update `body_text` if provided, call `sync_card_facets` if `categories`/`tags` provided, set `updated_at`, call `rebuild_card_fts`, commit, return `CardDetail`.
6. Implement `DELETE /api/cards/{id}` (204 or 404): call `delete_card_fts(conn, id)`, `DELETE FROM cards WHERE id = ?`, call `prune_unused_facets(conn)`, commit. (Phase 06 adds disk file cleanup hook.)
7. Implement `GET /api/cards`: filter `archived` (default `0`), optional `favorite`, `categories` (`OR` within list), `tags` (`OR` within list), `date_field` (`created_at|updated_at`) with `date_from` (`T00:00:00Z`) and `date_to` (`T23:59:59Z`) inclusive, `AND` across all active groups. When `q` is non-empty, intersect with `search_card_ids_with_rank(conn, q)`. Always order `pinned DESC` first, then `rank ASC` (when `q` non-empty and `sort` is default `updated_desc`) or explicit sort (`updated_desc`, `created_desc`, `created_asc`, `title_asc` case-insensitive). Return `{"items": CardSummary[], "total": len(items)}`.
8. Implement `GET /api/facets` returning sorted distinct category and tag names. Register `cards.router` in `backend/app/main.py`.
9. Write `backend/tests/test_cards.py` covering CRUD, summary omits `body_html`/`media`/`links`, OR-within/AND-across filters, date range inclusive bounds, pinned-above-others, archived hidden by default, bilingual search, generation metadata round-trips on POST/GET/PATCH and `null` clears it, search finds `negative_prompt` text, and `DELETE` removes card from search results + prunes unused tags/categories.

## Acceptance Criteria
- [ ] `GET /api/cards` returns `CardSummary` items excluding `body_html`; `GET /api/cards/{id}` returns full `CardDetail`.
- [ ] `DELETE /api/cards/{id}` removes card from `cards`, `cards_fts`, and prunes unreferenced facets.
- [ ] Filter logic enforces OR within categories, OR within tags, AND across groups.
- [ ] Pinned cards always appear above unpinned cards for every sort mode.
- [ ] `model`, `seed`, `negative_prompt` default to `null` and round-trip through create/read/update.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
