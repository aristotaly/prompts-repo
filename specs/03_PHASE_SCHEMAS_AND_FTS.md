# Phase 03: Pydantic DTOs & Centralized Bilingual FTS5 Engine
**Tier: DEEPSEEK**

## Goal
Define all Pydantic DTOs matching `docs/SPEC_API.md` Section 2 and implement the single centralized FTS5 sync and query helper (`R4`) with exact 7-column BM25 weight parity.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Sections 1 (`cards_fts` 7 columns + 7 weights) and 2 (`Shared DTO Schemas`).
- `backend/app/db.py` — `get_connection`, `init_db`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/schemas.py` — Exact Pydantic v2 models matching `docs/SPEC_API.md` Section 2.
- CREATE `backend/app/fts.py` — `rebuild_card_fts`, `delete_card_fts`, `prune_unused_facets`, `build_fts_query`, and `search_card_ids_with_rank`.
- CREATE `backend/tests/test_fts.py` — Regression suite for 7-column FTS parity, BM25 ranking, English prefix, Hebrew prefix fallback, OCR/link text indexing, and deletion cleanup (`R4`).

## Do Not Touch (Guardrails)
- Do not modify `backend/app/main.py`, `db.py`, `config.py`, or `sanitizer.py`.
- Do not add any FTS5 `INSERT`/`DELETE` SQL outside `backend/app/fts.py`.

## Implementation Steps
1. In `backend/app/schemas.py`, define Literal aliases (`CardType`, `CardColor`, `OcrStatus`, `LinkStatus`, `LinkSource`, `SortOption`, `DateField`, `ImportMode`) and exact Pydantic models: `HealthResponse`, `MediaItem`, `CardLink`, `CardSummary` (excludes `body_html`, `media`, `links`), `CardDetail` (inherits `CardSummary` + `body_html`, `media`, `links`), `CardListResponse`, `CardCreate`, `CardUpdate`, `FacetsResponse`, `LinkCreate`, `LinkUpdate`, `ImportResponse`. Include optional nullable `model`, `seed`, `negative_prompt` (`str | None`) in `CardSummary`, `CardDetail`, `CardCreate`, `CardUpdate`; add a shared `field_validator` normalizing blank strings to `None`.
2. In `backend/app/fts.py`, define `BM25_WEIGHTS = (0.0, 10.0, 6.0, 5.0, 2.0, 2.0, 1.5)` corresponding to the 7 `cards_fts` columns: `(card_id, title, tags, categories, body_text, ocr_text, link_text)`.
3. Implement `delete_card_fts(conn, card_id)` (`DELETE FROM cards_fts WHERE card_id = ?`).
4. Implement `rebuild_card_fts(conn, card_id)`: call `delete_card_fts`; fetch `cards` row (`title`, `body_text`), if missing return; aggregate space-joined `tags.name`, `categories.name`, `media.ocr_text`, and `card_links.title + extracted_text + fallback_notes`; append non-null `cards.model`, `cards.seed`, `cards.negative_prompt` to the `body_text` value (NO new FTS columns); execute `INSERT INTO cards_fts(card_id, title, tags, categories, body_text, ocr_text, link_text) VALUES (?, ?, ?, ?, ?, ?, ?)` (7 cols, 7 params).
5. Implement `prune_unused_facets(conn)` deleting `categories` and `tags` rows with zero rows in `card_categories` / `card_tags`.
6. Implement `build_fts_query(raw_q: str) -> str`: strip FTS syntax characters (`"`, `*`, `^`, `(`, `)`, `:`, `-`), split whitespace, wrap each non-empty token as `f'"{tok}"*'` joined by `AND` (return `""` if no tokens).
7. Implement `search_card_ids_with_rank(conn, raw_q: str) -> dict[str, float]`: run FTS5 query selecting `card_id, bm25(cards_fts, 0.0, 10.0, 6.0, 5.0, 2.0, 2.0, 1.5) AS rank` where `cards_fts MATCH ? ORDER BY rank ASC`; ALSO run parameterized `LIKE '%q%'` fallback across `(title || ' ' || tags || ' ' || categories || ' ' || body_text || ' ' || ocr_text || ' ' || link_text)` so Hebrew prefixed words (e.g., `בפרומפט` matching `פרומפט`) match; merge hits assigning `0.0` rank to LIKE-only fallback hits behind FTS hits (more negative BM25 = higher relevance).
8. Write `backend/tests/test_fts.py` testing: 7-col insert & 7-arg `bm25(...)` executes with zero `OperationalError`; title match ranks above body match; English prefix `promp` matches `prompting`; Hebrew query `פרומפט` matches `בפרומפט`; OCR text & link fallback notes match; a card with `model='flux-dev'`, `seed='0042'`, `negative_prompt='blurry'` is found by FTS queries `flux`, `0042`, `blurry`; `delete_card_fts` removes hits immediately.

## Acceptance Criteria
- [ ] `cards_fts` INSERT has 7 columns and 7 placeholders; `bm25()` has 7 weights.
- [ ] All DTO field names in `schemas.py` match `docs/SPEC_API.md` verbatim.
- [ ] `test_fts.py` passes English prefix, Hebrew substring fallback, BM25 order, OCR/link text, and delete checks.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
