# Phase 02: HTML Sanitizer Parity & FastAPI App Bootstrap
**Tier: FREE_128B**

## Goal
Implement strict backend HTML sanitization (`R1`) matching `docs/SPEC_API.md` Section 4 and bootstrap the FastAPI app with CORS (`allow_origins` + `allow_origin_regex`), `GET /api/health`, and `frontend/dist` static serving.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Sections 2 (`HealthResponse`) and 4 (`Shared HTML Sanitization Allowlist`).
- `backend/app/config.py` — `Settings`, `ensure_data_dirs`.
- `backend/app/db.py` — `get_connection`, `init_db`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/sanitizer.py` — `sanitize_html(raw_html: str) -> tuple[str, str]` returning `(clean_html, plain_text)`.
- CREATE `backend/app/main.py` — `create_app(settings: Settings | None = None) -> FastAPI`, module-level `app = create_app()`, `GET /api/health`, CORS middleware, and conditional SPA static mount.
- CREATE `backend/tests/test_app_bootstrap.py` — Tests for XSS stripping (`R1`), `data-media-id` preservation, `rel="noopener noreferrer"`, CORS regex/exact headers, and `/api/health`.

## Do Not Touch (Guardrails)
- Do not modify `backend/app/db.py` or `backend/app/config.py`.
- Do not add card, media, link, or backup routers in this phase.

## Implementation Steps
1. In `backend/app/sanitizer.py`, define exact constants matching `docs/SPEC_API.md` Section 4:
   - `ALLOWED_TAGS = {"a", "b", "blockquote", "br", "code", "div", "em", "i", "img", "li", "ol", "p", "pre", "strong", "ul"}`
   - `ALLOWED_ATTRIBUTES = {"img": {"src", "alt", "data-media-id"}, "a": {"href", "title", "target"}}` (do NOT include `"rel"` in `ALLOWED_ATTRIBUTES["a"]` because `nh3` forbids `"rel"` when `link_rel` is set).
   - `ALLOWED_URL_SCHEMES = {"http", "https"}`
   - Call `nh3.clean(raw_html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES, url_schemes=ALLOWED_URL_SCHEMES, link_rel="noopener noreferrer")`.
   - Derive `plain_text` with `BeautifulSoup(clean_html, "html.parser").get_text(" ", strip=True)` and collapse repeated whitespace with `re.sub(r"\s+", " ", text).strip()`.
2. In `backend/app/main.py`, build `create_app(settings=None)`: store `settings` on `app.state.settings`, call `ensure_data_dirs()` and `init_db(settings.db_path)` during app setup / lifespan.
3. Attach `CORSMiddleware` with `allow_origins=settings.cors_origin_list`, `allow_origin_regex=settings.cors_origin_regex or None`, `allow_credentials=False`, `allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"]`, `allow_headers=["Content-Type", "Accept"]`.
4. Add `GET /api/health`: verify `SELECT 1` on SQLite and return `{"status": "ok", "db": "ok", "tesseract_available": shutil.which("tesseract") is not None}`.
5. At the end of `create_app`, if `frontend/dist` exists relative to repo root, mount `/assets` and add a catch-all SPA `index.html` route that returns 404 for unknown `/api/*` and `/media/*` paths.
6. Write `backend/tests/test_app_bootstrap.py` verifying: `<script>alert(1)</script>`, `<img src=x onerror=alert(1) data-media-id="m1">` retains `data-media-id="m1"` and drops `onerror`, `<a href="javascript:alert(1)">x</a>` drops `href`, `<a href="https://example.com">ok</a>` gets `rel="noopener noreferrer"`, `<img src="/media/a.png" data-media-id="a">` keeps relative `src`, CORS allows `chrome-extension://abcdefghij` and exact `CORS_ORIGINS` while denying `https://evil.example`, and `/api/health` returns 200.

## Acceptance Criteria
- [ ] `nh3.clean` raises zero `ValueError` and enforces exact Section 4 allowlist.
- [ ] `<img src="/media/a.png" onerror="alert(1)" data-media-id="a">` preserves `src` + `data-media-id` and removes `onerror`.
- [ ] `CORS_ORIGIN_REGEX` matches `chrome-extension://` and `moz-extension://` while blocking untrusted origins.
- [ ] `GET /api/health` returns exact `HealthResponse` keys.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
