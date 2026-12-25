# Phase 12: Relative-URL API Client, App Shell & Sanitizer/Client Tests
**Tier: FREE_128B**

## Goal
Implement the relative-URL fetch client matching every parameter location in `docs/SPEC_API.md` Section 3, mount the initial `App` shell with persisted theme/density state, and verify `DOMPurify` + client parity in Vitest.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Section 3 (`REST Endpoint & Parameter Location Contract`).
- `frontend/src/types/library.ts` — DTO interfaces.
- `frontend/src/utils/sanitize.ts` — `sanitizeHtml`.

## Files to Create / Modify (Max 4)
- CREATE `frontend/src/api/client.ts` — All relative `/api/*` API functions.
- CREATE `frontend/src/main.tsx` — React root mounting `<App />` + importing `tokens.css`.
- CREATE `frontend/src/App.tsx` — Shell managing `theme` (`localStorage`), `density` (`2|3`, `localStorage`), `query` filters, `cards`, `total`, `facets`, and `selectedCard`.
- CREATE `frontend/src/__tests__/sanitize_and_client.test.ts` — Vitest unit tests verifying `DOMPurify` XSS parity (`R1`) and `client.ts` parameter locations.

## Do Not Touch (Guardrails)
- Do not hardcode `http://localhost:8000` or `http://127.0.0.1:8000` inside `frontend/src/`.
- Do not build `SearchFilterBar`, `CardGrid`, or `SplitDetailDialog` yet.

## Implementation Steps
1. In `frontend/src/api/client.ts`, implement typed functions using relative URLs:
   - `fetchHealth()`, `fetchFacets()`, `fetchCards(params: CardQueryParams)`, `fetchCard(id)`, `createCard(payload)`, `updateCard(id, payload)`, `deleteCard(id)`.
   - `uploadMedia(file: File, cardId?: string)` using `FormData` with `"file"` and optional `"card_id"` form field.
   - `retryOcr(mediaId)`, `addLink(cardId, url)`, `updateLink(linkId, payload)`, `refetchLink(linkId)`, `deleteLink(linkId)`.
   - `importBackup(file: File, mode: "merge" | "replace")` sending `mode` as **query param** (`/api/import?mode=${mode}`) and `file` as **multipart form field**.
   - Throw an `Error` with server status/detail on `!res.ok`.
2. In `frontend/src/main.tsx`, import `./styles/tokens.css` and render `<React.StrictMode><App /></React.StrictMode>`.
3. In `frontend/src/App.tsx`, initialize `theme` from `localStorage.getItem("pml_theme")` (default `"light"`) and apply `document.documentElement.setAttribute("data-theme", theme)`. Initialize `density` (`2` or `3`) from `localStorage.getItem("pml_density")` (default `3`). Fetch cards & facets when query params change.
4. In `frontend/src/__tests__/sanitize_and_client.test.ts`, assert: `<script>` and `onerror` stripped; `<img src="/media/a.png" data-media-id="a">` preserved; `<a href="javascript:alert(1)">` drops `href`; `<a href="https://example.com">` receives `rel="noopener noreferrer"`; arbitrary `data-evil="x"` stripped; `uploadMedia` posts `FormData` with `file` + `card_id`; `importBackup` puts `mode` in URL query string and `file` in `FormData`.

## Acceptance Criteria
- [ ] Zero hardcoded hostnames/ports appear in `frontend/src/api/client.ts`.
- [ ] `DOMPurify` test passes exact parity with backend sanitizer (keeps `data-media-id`, drops `onerror`/`javascript:`/`data-evil`).
- [ ] `importBackup` sends `?mode=...` in query and `file` in multipart form.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
