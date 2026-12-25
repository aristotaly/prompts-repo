# Phase 15: Inline Image-Paste Editor, Color Picker & Link Panel
**Tier: DEEPSEEK**

## Goal
Build the `contentEditable` inline media editor with `DOMPurify` parity (`R1`), `image/*` clipboard paste interception at cursor + drag-and-drop image files + mobile file-picker button (`R6`), automatic Hebrew RTL (`dir="auto"`), the visual card color picker, and the LinkPanel with manual Re-fetch and editable fallback notes.

## Context to Read (Batch in 1 Turn)
- `frontend/src/utils/sanitize.ts` — `sanitizeHtml`.
- `frontend/src/types/library.ts` — `MediaItem`, `CardLink`, `CARD_COLORS`.
- `frontend/src/api/client.ts` — `uploadMedia`, `addLink`, `updateLink`, `refetchLink`, `deleteLink`.

## Files to Create / Modify (Max 4)
- CREATE `frontend/src/components/InlineMediaEditor.tsx` — Rich-text `contentEditable` editor with `onPaste` + `onDragOver`/`onDrop` `image/*` interceptors, `dir="auto"`, and explicit "Insert Image" `<input type="file">`.
- CREATE `frontend/src/components/ColorPicker.tsx` — Visual swatch picker for `default` + 8 Keep tints.
- CREATE `frontend/src/components/LinkPanel.tsx` — Add-link input, status badges (`pending`/`done`/`extraction_failed`), Re-fetch, Delete, and editable `fallback_notes`.
- CREATE `frontend/src/__tests__/editor_and_links.test.tsx` — Vitest tests for `image/*` blob paste, file-picker insert, XSS paste blocked, color selection, and link Re-fetch / fallback notes.

## Do Not Touch (Guardrails)
- Do not modify `App.tsx`, `CardTile.tsx`, `CardGrid.tsx`, or `backend/`.
- Do not assign raw unsanitized HTML to `innerHTML` anywhere.

## Implementation Steps
1. In `InlineMediaEditor.tsx`, render a `contentEditable` `<div dir="auto">` initialized via `sanitizeHtml(value)`. On `onPaste`:
   - Inspect `e.clipboardData.items` for any item with `item.type.startsWith("image/")`. If found, call `e.preventDefault()`, convert via `item.getAsFile()`, call `uploadMedia(file, cardId)`, insert sanitized `<img src="${media.url}" data-media-id="${media.id}" alt="Pasted image" />` at the active `Selection` range (or append to editor end if no range), notify `onMediaUploaded(media)`, and emit `onChange(sanitizeHtml(el.innerHTML))`.
   - If text/HTML paste (no image item), call `e.preventDefault()`, sanitize `text/html` (or escape `text/plain`), insert safely at cursor, emit `onChange`.
   - Add an `"Insert Image"` button triggering hidden `<input type="file" accept="image/png,image/jpeg,image/webp,image/gif" />` calling the same upload+insert helper for mobile/phone parity (`R6`).
   - Drag-and-drop: extract the upload+insert logic into one shared helper `uploadAndInsertImage(file: File)` used by paste, file picker, and drop. On `onDragOver` call `e.preventDefault()` and show a drop highlight; on `onDrop` call `e.preventDefault()`, place the caret at the drop point when supported (`document.caretRangeFromPoint` / `caretPositionFromPoint`, else keep current selection), and for each `e.dataTransfer.files` item with `type.startsWith("image/")` call `uploadAndInsertImage(file)`. Backend enforces PNG/JPEG/WebP/GIF up to 15 MB.
   - Show an inline uploading indicator and error banner if upload fails (e.g., 413/415).
2. In `ColorPicker.tsx`, render 9 circular swatch buttons (`CARD_COLORS`), `aria-pressed={value === color}`, `aria-label={`Color ${color}`}`, using `var(--tint-${color})`.
3. In `LinkPanel.tsx`, render an add-URL input + `"Add"` button (`addLink`), and for each link render clickable URL, status badge (`pending` / `done` / `extraction_failed`), `error_message` tooltip/text when failed, editable `fallback_notes` textarea saving via `updateLink` on blur/Save button, `"Re-fetch"` button (`refetchLink`), and `"Remove"` button (`deleteLink`).
4. Write `frontend/src/__tests__/editor_and_links.test.tsx` mocking `client.ts` to verify: pasting a PNG blob calls `uploadMedia` and inserts `<img data-media-id="...">`; picking a file via input inserts image; dropping a PNG file fires `onDrop`, calls `uploadMedia`, and inserts `<img data-media-id="...">`; the editor has `dir="auto"`; pasting `<img onerror=alert(1) src=x>` strips `onerror`; LinkPanel saves `fallback_notes` and triggers `refetchLink`.

## Acceptance Criteria
- [ ] Pasting `image/*` blob or choosing a file inserts `<img data-media-id="..." src="/media/...">` inline.
- [ ] Raw pasted `<script>`/`onerror` payloads are stripped via `sanitizeHtml`.
- [ ] Dropping `image/*` files into the editor uses the same upload+insert helper as paste.
- [ ] The editor element has `dir="auto"`.
- [ ] `LinkPanel` exposes Re-fetch and editable `fallback_notes` for failed or paywalled links.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
