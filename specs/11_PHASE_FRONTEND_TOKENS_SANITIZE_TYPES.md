# Phase 11: Theme Tokens, TypeScript DTOs & Frontend DOMPurify Sanitizer
**Tier: FREE_128B**

## Goal
Create `index.html`, light/dark theme + 9 Keep tint CSS variables, TypeScript interfaces matching `docs/SPEC_API.md` verbatim, and the `DOMPurify` sanitizer matching `backend/app/sanitizer.py` 1:1 (`R1`).

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Sections 2 (`DTO Schemas`), 4 (`Shared HTML Sanitization Allowlist`), and 5 (`Theme & Card Color Tokens`).
- `backend/app/sanitizer.py` — Exact allowlist parity check.

## Files to Create / Modify (Max 4)
- CREATE `frontend/index.html` — Minimal Vite entry HTML pointing to `/src/main.tsx`.
- CREATE `frontend/src/styles/tokens.css` — Exact light/dark theme tokens, 9 card tints, responsive breakpoints (`<640px` mobile), and clean base styles.
- CREATE `frontend/src/types/library.ts` — Exact TS types (`CardSummary`, `CardDetail`, `MediaItem`, `CardLink`, `CardQueryParams`, `FacetsResponse`, `ImportResponse`, `CARD_COLORS`).
- CREATE `frontend/src/utils/sanitize.ts` — `sanitizeHtml(rawHtml: string): string` wrapping `DOMPurify` with Section 4 parity.

## Do Not Touch (Guardrails)
- Do not modify `backend/` or `frontend/package.json`.
- Do not alter any hex values specified in `docs/SPEC_API.md` Section 5.

## Implementation Steps
1. Create `frontend/index.html`:
   - Include `<meta name="viewport" content="width=device-width, initial-scale=1.0" />` for mobile/phone parity (`R6`).
   - Render `<div id="root"></div>` and `<script type="module" src="/src/main.tsx"></script>`.
2. In `frontend/src/styles/tokens.css`:
   - `[data-theme="light"]`: `--bg: #f6f6f8`, `--card: #ffffff`, `--border: #dfdfe5`, `--accent: #0667d8`, `--text: #18181b`, `--muted: #64646e`, plus all 9 `--tint-*` light hex values verbatim from `docs/SPEC_API.md` Section 5.
   - `[data-theme="dark"]`: `--bg: #101012`, `--card: #202023`, `--border: #353538`, `--accent: #65adff`, `--text: #f4f4f5`, `--muted: #a1a1aa`, plus all 9 `--tint-*` dark hex values verbatim from Section 5.
   - Add `.grid-cols-2` (`repeat(2, minmax(0, 1fr))`), `.grid-cols-3` (`repeat(3, minmax(0, 1fr))`), collapsing both to `1fr` under `@media (max-width: 639px)` (`R6`), and `.dialog-backdrop` (`backdrop-filter: blur(8px)`).
3. In `frontend/src/types/library.ts`:
   - Export exact string unions matching `docs/SPEC_API.md`: `CardType`, `CardColor`, `OcrStatus`, `LinkStatus`, `LinkSource`, `SortOption`, `DateField`, `ImportMode`.
   - Export `CARD_COLORS` tuple (`["default","coral","peach","sand","mint","sage","fog","storm","dusk"]`).
   - Export `MediaItem`, `CardLink`, `CardSummary` (no `body_html`/`media`/`links`), `CardDetail` (extends `CardSummary`), `CardCreate`, `CardUpdate`, `CardListResponse` (all card DTOs include `model: string | null`, `seed: string | null`, `negative_prompt: string | null`), `FacetsResponse`, `ImportResponse`, `HealthResponse`, `CardQueryParams`.
4. In `frontend/src/utils/sanitize.ts`:
   - Register one module-level `DOMPurify.addHook("afterSanitizeAttributes", ...)` setting `rel="noopener noreferrer"` on every `<a>` element.
   - Call `DOMPurify.sanitize(rawHtml, { ALLOWED_TAGS: ["a","b","blockquote","br","code","div","em","i","img","li","ol","p","pre","strong","ul"], ALLOWED_ATTR: ["src","alt","data-media-id","href","title","target"], ALLOWED_URI_REGEXP: /^(?:https?:|\/)/i, ALLOW_DATA_ATTR: false })`.
   - Note: `ALLOWED_ATTR` keeps explicit `data-media-id` while `ALLOW_DATA_ATTR: false` blocks arbitrary `data-*` attributes.

## Acceptance Criteria
- [ ] All hex values in `tokens.css` match `docs/SPEC_API.md` Section 5 verbatim.
- [ ] `sanitize.ts` tag, attribute, `rel`, and URI scheme allowlist matches `backend/app/sanitizer.py` 1:1.
- [ ] `npm run typecheck && npm run lint` passes with zero errors.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test -- --passWithNoTests
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
