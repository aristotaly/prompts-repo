# Phase 13: Unified Search Bar, Filter Pills & Compact Date Sheet
**Tier: FREE_128B**

## Goal
Build the unified "search everything" bar with live result count, multi-select category/tag filter pills, sort control, grid-density toggle, Archive/Favorite/Theme toggles, Reset button, and compact Created/Updated date-filter sheet.

## Context to Read (Batch in 1 Turn)
- `frontend/src/types/library.ts` — `CardQueryParams`, `FacetsResponse`, `SortOption`, `DateField`.
- `frontend/src/styles/tokens.css` — CSS variable names (`--bg`, `--card`, `--border`, `--accent`, `--text`, `--muted`).

## Files to Create / Modify (Max 4)
- CREATE `frontend/src/components/DateFilterSheet.tsx` — Compact popover/sheet with `Created` vs `Updated` tabs and `Single Date` vs `Date Range` selection.
- CREATE `frontend/src/components/SearchFilterBar.tsx` — Unified search bar, live result count, category/tag pills, sort select, density toggle (2 vs 3), Archive toggle, Favorite filter toggle, Theme toggle, New Card button, Reset button.
- CREATE `frontend/src/__tests__/search_and_date.test.tsx` — Vitest tests for tabs, single/range date emit, multi-select pills, and Reset clearing all active filters.

## Do Not Touch (Guardrails)
- Do not modify `App.tsx` in this phase (Phase 14 wires both `SearchFilterBar` and `CardGrid`).
- Do not install external date-picker libraries (use native `<input type="date">`).

## Implementation Steps
1. Build `DateFilterSheet.tsx` accepting `{dateField, dateFrom, dateTo, onChange, onClose}`:
   - Two accessible tab buttons (`role="tab"`): `Created` (`created_at`) and `Updated` (`updated_at`).
   - Mode toggle: `Single Date` (sets `dateFrom = value` and `dateTo = value`) vs `Date Range` (`From` and `To` date inputs).
   - `Clear Dates` button invoking `onChange({dateField, dateFrom: "", dateTo: ""})`.
   - `Close` button invoking `onClose()`.
2. Build `SearchFilterBar.tsx` accepting `searchInputRef`, `params`, `facets`, `total`, `density`, `theme`, `onParamsChange`, `onReset`, `onDensityChange`, `onThemeToggle`, `onNewCard`, and optional `rightSlot` (for `BackupMenu` in Phase 16):
   - Unified search `<input ref={searchInputRef} dir="auto">` (automatic Hebrew RTL / English LTR) (`placeholder="Search titles, prompts, tags, OCR, links..."`) + live badge `"{total} results"`.
   - Sort `<select>` (`updated_desc`, `created_desc`, `created_asc`, `title_asc`).
   - Date button toggling `DateFilterSheet` popover (highlight active when `dateFrom || dateTo`).
   - Archive toggle (`archived`), Favorites toggle (`favorite`), 2-col/3-col density toggle, Theme toggle, New Card button, and Reset button.
   - Two scrollable multi-select pill rows: Categories (`facets.categories`) and Tags (`facets.tags`).
3. Write `frontend/src/__tests__/search_and_date.test.tsx`:
   - Switching `Created`/`Updated` tabs emits updated `dateField`.
   - Selecting a date in `Single Date` mode sets both `dateFrom` and `dateTo`.
   - Selecting `Date Range` sets `dateFrom` and `dateTo` independently.
   - Clicking multiple category/tag pills toggles multi-selection arrays; Reset clears `q`, categories, tags, dates, and `favorite`.
   - Live result count updates with `total`.
   - The search `<input>` has attribute `dir="auto"`.

## Acceptance Criteria
- [ ] `DateFilterSheet` supports `Created`/`Updated` tabs and `Single Date`/`Date Range` selection.
- [ ] `SearchFilterBar` displays live result count, multi-select pills, density toggle, Archive toggle, Theme toggle, and Reset button.
- [ ] `searchInputRef` forwards cleanly to the search `<input>`.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
