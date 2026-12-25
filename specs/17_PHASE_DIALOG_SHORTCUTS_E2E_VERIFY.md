# Phase 17: Dialog, Shortcuts & Backup Tests + Final Build Verification
**Tier: FREE_128B**

## Goal
Add Vitest regression coverage for `SplitDetailDialog` (500ms autosave, `Cmd/Ctrl+S` flush, Delete confirmation modal, OCR retry), `BackupMenu`, and `useKeyboardShortcuts`, then run the full cumulative backend + frontend suites and production Vite build.

## Context to Read (Batch in 1 Turn)
- `frontend/src/components/SplitDetailDialog.tsx` — Exposed `flushSave`, delete modal, OCR retry.
- `frontend/src/components/BackupMenu.tsx` — Export/Import flow.
- `frontend/src/hooks/useKeyboardShortcuts.ts` — Editable-element guards.
- `frontend/src/App.tsx` — End-to-end wiring.

## Files to Create / Modify (Max 4)
- CREATE `frontend/src/__tests__/dialog_and_shortcuts.test.tsx` — Final frontend test suite.

## Do Not Touch (Guardrails)
- Do not modify backend or frontend source files unless a test exposes a real bug (if so, stop and report before expanding scope).
- Do not add speculative polish features or new dependencies.

## Implementation Steps
1. In `frontend/src/__tests__/dialog_and_shortcuts.test.tsx`, use `vi.useFakeTimers()` where needed and mock `client.ts` to test:
   - Typing in the dialog title triggers zero API calls before 500ms and exactly one `updateCard` call after 500ms, displaying `"Saved"`.
   - Pressing `Cmd/Ctrl+S` inside the dialog flushes pending changes immediately without waiting 500ms.
   - Pressing `Escape` flushes pending changes and invokes `onClose`.
   - Clicking `Delete` opens the confirmation modal without calling `deleteCard`; clicking `Cancel` keeps the card; clicking `Confirm Delete` invokes `deleteCard(card.id)`.
   - Clicking `Retry OCR` on a `failed` media item calls `retryOcr(media.id)`.
   - Pressing `/` focuses the search input outside editors; pressing `n` triggers `onNewCard` outside editors; neither fires while typing inside an `<input>` or `contentEditable`.
   - `BackupMenu` renders `/api/export` download link and calls `importBackup(zipFile, "replace")` when mode is set to `replace`.
   - The dialog title input has `dir="auto"`; editing `Model`, `Seed`, and `Negative prompt` inside the `Generation metadata` block sends them in the debounced `updateCard` payload, and clearing one sends `null`.
2. Run the full cumulative verification command including `npm run build` to produce `frontend/dist` for single-port FastAPI serving.

## Acceptance Criteria
- [ ] All backend `pytest` and `ruff check .` checks pass.
- [ ] All frontend `typecheck`, `lint`, `test`, and `build` checks pass.
- [ ] `frontend/dist/index.html` is generated cleanly with relative asset paths.
- [ ] Delete modal, 500ms autosave, `Cmd/Ctrl+S`, OCR retry, shortcuts, BackupMenu, `dir="auto"`, and generation metadata tests all pass.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test && npm run build
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
