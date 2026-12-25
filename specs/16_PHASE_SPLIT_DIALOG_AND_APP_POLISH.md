# Phase 16: Split Detail Dialog, Keyboard Shortcuts & Backup Menu
**Tier: FREE_128B**

## Goal
Build the blurred-backdrop split detail dialog (full-res media + OCR retry left; editor/metadata/links/color/delete-confirm right; `<640px` mobile stacked), 500ms debounced autosave with `"Saved"` indicator, keyboard shortcuts (`O4`), ZIP Backup/Restore menu (`R5`), and optional collapsible image-generation metadata inputs, then mount into `App.tsx`.

## Context to Read (Batch in 1 Turn)
- `frontend/src/components/InlineMediaEditor.tsx`, `ColorPicker.tsx`, `LinkPanel.tsx` — Component props.
- `frontend/src/App.tsx` — Active shell state.
- `frontend/src/api/client.ts` — `updateCard`, `deleteCard`, `retryOcr`, `importBackup`.

## Files to Create / Modify (Max 4)
- CREATE `frontend/src/components/SplitDetailDialog.tsx` — Split dialog (`dir="auto"` title), collapsible `model`/`seed`/`negative_prompt` inputs, 500ms debounced autosave, `flushSave()`, OCR status/retry gallery, permanent Delete confirmation modal.
- CREATE `frontend/src/components/BackupMenu.tsx` — Export ZIP button (`/api/export`) and Import ZIP file picker (`merge` / `replace`).
- CREATE `frontend/src/hooks/useKeyboardShortcuts.ts` — `/` focuses search, `n` creates new card (outside inputs/editors), `Cmd/Ctrl+S` flushes autosave (`O4`).
- MODIFY `frontend/src/App.tsx` — Mount `SplitDetailDialog`, `BackupMenu` (inside `SearchFilterBar` `rightSlot`), and `useKeyboardShortcuts`.

## Do Not Touch (Guardrails)
- Do not modify `backend/` or Phase 13–15 component files.
- Do not allow deleting a card without explicit confirmation inside the dialog's modal.

## Implementation Steps
1. In `SplitDetailDialog.tsx`, use `forwardRef` exposing `flushSave(): Promise<void>` via `useImperativeHandle`:
   - Maintain local draft state (`title`, `body_html`, `card_type`, `color`, `categoriesText`, `tagsText`, `pinned`, `favorite`, `archived`, `model`, `seed`, `negative_prompt`, `media`, `links`).
   - Debounce `updateCard(card.id, draftPatch)` by `500ms`; display subtle status indicator (`"Saving..."` / `"Saved"` / `"Save failed"`).
   - Flush pending save on `Escape`, backdrop click, Close button, or `Cmd/Ctrl+S`, then close (for Escape/backdrop/Close).
   - Desktop layout: 2-column split inside blurred backdrop (`backdrop-filter: blur(8px)`) — LEFT: full-res media previews (`/media/{filename}`, NOT thumbs) with OCR status badge (`pending`/`done`/`failed`), OCR text snippet, and `"Retry OCR"` button (`retryOcr`); RIGHT: title input (`dir="auto"`), `card_type` select, `InlineMediaEditor`, comma-separated categories & tags inputs, `LinkPanel`, `ColorPicker`, pin/favorite/archive toggles, `"Copy Prompt"` button (`O1`), a collapsed-by-default `<details><summary>Generation metadata</summary>` block (auto-open when any of the 3 is non-null) with optional inputs `Model` (`model`), `Seed` (`seed`, text input), and `Negative prompt` (`negative_prompt`, `<textarea>`), all with `dir="auto"`; blank values are sent as `null`; and `"Delete"` button opening an inline confirmation modal (`"Permanently delete this card?"` -> `Confirm Delete` / `Cancel`).
   - Mobile (`@media (max-width: 639px)`): full-screen stacked layout (editor/metadata + media gallery scrollable vertically).
2. In `BackupMenu.tsx`, render `<a href="/api/export" download="library_backup.zip">Export ZIP</a>`, a mode `<select>` (`merge` | `replace`), and an `"Import ZIP"` file input calling `importBackup(file, mode)`, showing imported counts or error message and triggering `onImported()` to reload cards/facets.
3. In `useKeyboardShortcuts.ts`, attach `keydown` listener: on `Cmd/Ctrl+S` always call `e.preventDefault(); onFlushSave();`. On `/` (without Ctrl/Meta/Alt) focus `searchInputRef` when active element is not `INPUT`, `TEXTAREA`, or `isContentEditable`. On `n` (without Ctrl/Meta/Alt) call `onNewCard()` under the same editable-element guard.
4. Wire `SplitDetailDialog`, `BackupMenu`, and `useKeyboardShortcuts` in `frontend/src/App.tsx`, refreshing the grid when a dialog saves, deletes, or finishes import.

## Acceptance Criteria
- [ ] Left pane shows full-resolution images with OCR status and Retry OCR button.
- [ ] Edits autosave after 500ms with `"Saved"` indicator; `Cmd/Ctrl+S` flushes immediately.
- [ ] Delete requires clicking Confirm in the confirmation modal before calling `DELETE /api/cards/{id}`.
- [ ] `/` and `n` shortcuts ignore keystrokes inside inputs, textareas, and `contentEditable` editors.
- [ ] Dialog title and negative-prompt inputs use `dir="auto"`; metadata inputs are optional and autosave with the draft.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
