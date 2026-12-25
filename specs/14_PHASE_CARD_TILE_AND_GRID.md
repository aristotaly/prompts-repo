# Phase 14: Media-First Card Tiles, Pinned/Others Grid & Copy Prompt
**Tier: FREE_128B**

## Goal
Build media-first card tiles with lazy WebP thumbnails (`O3`), tint colors, favorite/pin/archive actions, one-click Copy Prompt (`O1`), automatic Hebrew RTL (`dir="auto"`), and drag-and-drop image upload onto tiles; build the responsive Pinned/Others grid (`R6`) and wire into `App.tsx`.

## Context to Read (Batch in 1 Turn)
- `frontend/src/types/library.ts` — `CardSummary`, `CardQueryParams`.
- `frontend/src/App.tsx` — Existing shell state.
- `frontend/src/components/SearchFilterBar.tsx` — Props signature.
- `frontend/src/styles/tokens.css` — Card tints and `.grid-cols-2` / `.grid-cols-3` classes.

## Files to Create / Modify (Max 4)
- CREATE `frontend/src/components/CardTile.tsx` — Media-first tile (`dir="auto"` title/body, `onDragOver`/`onDrop` image upload) with `loading="lazy"` thumb, rounded corners, subtle border, card tint background, title + muted subtitle (`body_preview`), optional `card_type` badge, favorite/pin/archive toggles, and Copy Prompt button (`O1`).
- CREATE `frontend/src/components/CardGrid.tsx` — Renders `Pinned` section above `Others`, respecting desktop `density` (`2|3`) and 1-col `<640px` mobile layout (`R6`).
- MODIFY `frontend/src/App.tsx` — Render `SearchFilterBar` and `CardGrid`, persisting `theme` and `density` to `localStorage`, wiring pin/favorite/archive mutations, and handling tile image drops.
- CREATE `frontend/src/__tests__/grid_and_tiles.test.tsx` — Vitest tests for Pinned-above-Others, lazy `<img>`, tint color class/var, Copy Prompt clipboard write + `"Copied"` feedback, and theme persistence.

## Do Not Touch (Guardrails)
- Do not modify `SearchFilterBar.tsx`, `DateFilterSheet.tsx`, or `backend/`.
- Do not load full-resolution `/media/{filename}` inside `CardTile` (always use `card.thumb_url`).

## Implementation Steps
1. Build `CardTile.tsx`: render `style={{ backgroundColor: "var(--tint-" + card.color + ")" }}`, optional `<img src={card.thumb_url} alt={card.title || "Card media"} loading="lazy" />`, title (`"Untitled"` fallback muted if empty) with `dir="auto"`, muted subtitle (`card.body_preview`) with `dir="auto"`, optional `card_type` badge (hidden when `"general"`), up to 3 visible tag pills (`+N` if more). Action buttons call `e.stopPropagation()` before triggering `onToggleFavorite`, `onTogglePin`, `onToggleArchive`.
2. Add Copy Prompt button (`O1`) inside `CardTile`: calls `navigator.clipboard.writeText(card.body_text)`, sets local `"copied"` state showing `"Copied"` for 1500ms, uses `e.stopPropagation()` so tile dialog does not open.
3. Add drag-and-drop to `CardTile`: on `onDragOver` call `e.preventDefault()` when `e.dataTransfer.types` includes `"Files"` and add a highlight class; on `onDragLeave` remove it; on `onDrop` call `e.preventDefault(); e.stopPropagation();` and pass `Array.from(e.dataTransfer.files).filter(f => f.type.startsWith("image/"))` to optional prop `onDropImages(card.id, files)`. Pass `onDropImages` through `CardGrid` to each tile. In `App.tsx`, implement it: for each dropped file call `uploadMedia(file, cardId)`, then `fetchCard(cardId)`, append sanitized `<img src="${media.url}" data-media-id="${media.id}" alt="Dropped image" />` to `body_html`, call `updateCard(cardId, { body_html })` (backend then attaches the media and indexes OCR), and refresh the grid. Backend enforces PNG/JPEG/WebP/GIF and 15 MB; show the error message on 413/415. Ignore non-image files.
4. Build `CardGrid.tsx`: split `cards` into `pinnedCards` and `otherCards`. Render `<section aria-label="Pinned">` (only if non-empty) above `<section aria-label="Others">`. Apply `.grid-cols-2` or `.grid-cols-3` based on `density`. Show clean empty state when `cards.length === 0`.
5. Update `frontend/src/App.tsx` to render `SearchFilterBar` + `CardGrid`, persisting `pml_theme` and `pml_density` to `localStorage`. On tile pin/favorite/archive click, call `updateCard` and refresh list + facets.
6. Write `frontend/src/__tests__/grid_and_tiles.test.tsx` covering: Pinned renders before Others; `thumb_url` renders with `loading="lazy"`; Copy Prompt invokes mocked `navigator.clipboard.writeText(body_text)` and displays `"Copied"`; theme toggle updates `data-theme` and `localStorage`; density toggle switches grid class; tile title and subtitle have `dir="auto"`, and the search input rendered by `App` has `dir="auto"`; dropping a PNG `File` on a tile calls `uploadMedia(file, card.id)` then `updateCard` with `body_html` containing `data-media-id`, while dropping a `text/plain` file calls nothing.

## Acceptance Criteria
- [ ] Grid displays `Pinned` section strictly above `Others`.
- [ ] Grid thumbnails use `card.thumb_url` with `loading="lazy"`.
- [ ] Copy Prompt writes `card.body_text` to clipboard and shows `"Copied"`.
- [ ] Theme and density survive component remount via `localStorage`.
- [ ] Tile title/subtitle and search input render `dir="auto"`.
- [ ] Dropping `image/*` files onto a tile uploads and attaches them to that card.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
