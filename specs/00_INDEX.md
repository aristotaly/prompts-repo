# Prompt & Media Library — NIM 128B Execution Index

## Architecture & Global Invariants
- **Single-Port Full-Stack:** Python 3.11+ FastAPI serves `/api/*`, `/media/*`, and built React + TypeScript + Vite static assets (`frontend/dist`) from one port using relative URLs (`/api/...`, `/media/...`).
- **Tailscale Serve Ready:** Env vars `APP_HOST` (`127.0.0.1`), `APP_PORT` (`8000`), `DATA_DIR` (`./data`), `CORS_ORIGINS` (exact comma-separated origins), `CORS_ORIGIN_REGEX` (default `^(chrome|moz)-extension://[a-zA-Z0-9-]+$`).
- **Storage:** SQLite (`{DATA_DIR}/library.db`, WAL mode, `foreign_keys=ON`, `busy_timeout=5000`, FTS5 `unicode61`) + local media (`{DATA_DIR}/media/`, `{DATA_DIR}/media/thumbs/`).
- **Zero Unrequested Extras (Out of Scope v1):** Cloud sync, auth, native mobile app, direct AI image/LLM API calls, Collections/Folders (`O2` dropped), Trash/soft-delete, and building the browser extension itself.
- **Approved Enhancements:** `R1` HTML sanitization parity (`nh3` + `DOMPurify`), `R2` SSRF guardrails on initial URL + redirect hops + 5 MB cap, `R3` WAL + concurrency hardening, `R4` centralized FTS5 sync + bilingual tests, `R5` ZIP backup/restore, `R6` mobile parity + file-picker fallback, `O1` Copy Prompt, `O3` WebP thumbnails + lazy grid images, `O4` keyboard shortcuts (`/`, `n`, `Cmd/Ctrl+S`).
- **Later Additions:** `A1` automatic Hebrew RTL (`dir="auto"` on card titles, editor, search input, metadata inputs), `A2` drag-and-drop `image/*` upload onto editor and card tiles, `A3` optional card metadata `model`, `seed`, `negative_prompt` (nullable, searchable, backed up), `A4` cleanup of unattached media older than `UNATTACHED_MEDIA_TTL_HOURS`.

## NIM 128B Agent Operating Rules (40 RPM & Loop Protection)
- **One Phase Per Fresh Session:** Read only `docs/SPEC_API.md` (when listed) + files under `Context to Read (Batch in 1 Turn)`. Batch all file reads in your first turn to preserve the ~40 RPM budget.
- **1–4 Files Max Per Phase:** Do not touch files outside `Files to Create / Modify (Max 4)`. No speculative refactors or unrequested packages.
- **Stop & Escalation:** If a verification command fails twice with the exact same error, or a referenced symbol/file is missing, halt and report the verbatim error output. Any such escalation goes to `Tier: DEEPSEEK`.
- **Model Tiers:** Each phase is tagged `[Tier: DEEPSEEK]` (heavy/complex: SQLite WAL, FTS5 English/Hebrew search, redirect-safe SSRF, inline paste + drag-and-drop editor, ZIP backup/restore, escalations) or `[Tier: FREE_128B]` (grunt work: bootstrap, schemas, standard CRUD, tokens, simple UI, test execution).

## Multi-Model Handoff Rule
1. Lesser/Free LLM (`FREE_128B`): return requested verbatim file slices only (input ≤2.5K tokens); no spec or chat history re-sent.
2. Lesser/Free LLM (`FREE_128B`): run the cumulative verification commands (input ≤1.5K tokens) and return pass/fail JSON only.
3. DeepSeek (`DEEPSEEK`): phase planning + codegen (input ≤6K tokens: one phase `.md` + context slice + relevant `SPEC_API.md` section).
4. DeepSeek (`DEEPSEEK`): failure diagnosis only (input ≤3.5K tokens), receiving only the last 25 error lines + the failing diff; escalate to the user after 2 identical failures.

## Dependency Graph & Phase Order
```text
SPEC_API.md (shared read-only contract)
  -> 01_PHASE_BACKEND_CONFIG_DB.md  [Tier: DEEPSEEK]
  -> 02_PHASE_SANITIZER_AND_APP.md  [Tier: FREE_128B]
  -> 03_PHASE_SCHEMAS_AND_FTS.md  [Tier: DEEPSEEK]
  -> 04_PHASE_CARDS_ROUTER.md  [Tier: FREE_128B]
  -> 05_PHASE_MEDIA_SERVICES.md  [Tier: FREE_128B]
  -> 06_PHASE_MEDIA_ROUTER_AND_CLEANUP.md  [Tier: FREE_128B]
  -> 07_PHASE_LINK_SERVICE_AND_ROUTER.md  [Tier: DEEPSEEK]
  -> 08_PHASE_LINK_AUTODETECT.md  [Tier: FREE_128B]
  -> 09_PHASE_BACKUP_EXPORT_IMPORT.md  [Tier: DEEPSEEK]
  -> 10_PHASE_FRONTEND_SCAFFOLD.md  [Tier: FREE_128B]
  -> 11_PHASE_FRONTEND_TOKENS_SANITIZE_TYPES.md  [Tier: FREE_128B]
  -> 12_PHASE_FRONTEND_API_AND_ENTRY.md  [Tier: FREE_128B]
  -> 13_PHASE_SEARCH_BAR_AND_DATE_SHEET.md  [Tier: FREE_128B]
  -> 14_PHASE_CARD_TILE_AND_GRID.md  [Tier: FREE_128B]
  -> 15_PHASE_INLINE_EDITOR_AND_LINKS.md  [Tier: DEEPSEEK]
  -> 16_PHASE_SPLIT_DIALOG_AND_APP_POLISH.md  [Tier: FREE_128B]
  -> 17_PHASE_DIALOG_SHORTCUTS_E2E_VERIFY.md  [Tier: FREE_128B]
```

## Shared Cumulative Verification Commands
```bash
# Backend (Phases 01-09)
cd backend && pytest && ruff check .

# Frontend Scaffold (Phases 10-11)
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test -- --passWithNoTests

# Full Stack (Phases 12-16)
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test

# Final Build Verification (Phase 17)
cd backend && pytest && ruff check . && cd ../frontend && npm run typecheck && npm run lint && npm test && npm run build
```

## Environment Variables
| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_HOST` | `127.0.0.1` | Uvicorn bind host |
| `APP_PORT` | `8000` | Uvicorn single-port listener |
| `DATA_DIR` | `./data` | Root for `library.db`, `media/`, `media/thumbs/` |
| `CORS_ORIGINS` | `""` | Exact allowed origins (comma-separated, no wildcards) |
| `CORS_ORIGIN_REGEX` | `^(chrome\|moz)-extension://[a-zA-Z0-9-]+$` | Regex for extension origins (`""` disables) |
| `MAX_UPLOAD_MB` | `15` | Per-image upload cap |
| `LINK_TIMEOUT_SEC` | `10` | Per-hop/total link fetch timeout |
| `UNATTACHED_MEDIA_TTL_HOURS` | `24` | Age before abandoned `card_id IS NULL` media is deleted |
