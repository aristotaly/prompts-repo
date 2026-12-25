# Phase 07: Link Extraction Service (Redirect-Hop SSRF Guard) & Router
**Tier: DEEPSEEK**

## Goal
Implement safe link text extraction (`R2`) validating the initial URL AND every redirect hop against private/loopback/reserved IPs, with 10s timeout, 5 MB cap, editable fallback notes, manual re-fetch, and FTS5 sync.

## Context to Read (Batch in 1 Turn)
- `docs/SPEC_API.md` — Sections 1 (`card_links`), 2 (`CardLink`, `LinkCreate`, `LinkUpdate`), and 3 (`/api/cards/{id}/links`, `/api/links/*`).
- `backend/app/config.py` — `Settings.link_timeout_sec`.
- `backend/app/fts.py` — `rebuild_card_fts`.

## Files to Create / Modify (Max 4)
- CREATE `backend/app/services/link_service.py` — `extract_urls_from_text`, `validate_safe_url`, `fetch_url_safely`, `extract_link_job`.
- CREATE `backend/app/routers/links.py` — `POST /api/cards/{id}/links`, `PATCH /api/links/{id}`, `POST /api/links/{id}/refetch`, `DELETE /api/links/{id}`.
- MODIFY `backend/app/main.py` — Register `links.router`.
- CREATE `backend/tests/test_links.py` — Tests for initial SSRF block, **302 redirect-hop SSRF block**, max 5 redirects, >5 MB streaming cap, timeout -> `extraction_failed`, fallback notes FTS5 search, refetch, and delete FTS5 cleanup.

## Do Not Touch (Guardrails)
- Do not set `follow_redirects=True` on `httpx.Client` (manual hop-by-hop validation is mandatory).
- Do not add automatic infinite retries on fetch failure.

## Implementation Steps
1. In `backend/app/services/link_service.py`, set `MAX_REDIRECTS = 5`, `MAX_RESPONSE_BYTES = 5 * 1024 * 1024`, and `URL_REGEX = re.compile(r"https?://[^\s<>\"'()]+")`.
2. Implement `validate_safe_url(url: str) -> None`: parse with `urllib.parse.urlparse`; require `scheme in {"http", "https"}` and non-empty `hostname`; resolve via `socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)`; reject empty results; for every resolved IP check `ipaddress.ip_address(ip_str)` and raise `ValueError("ssrf_blocked")` if `is_private or is_loopback or is_link_local or is_reserved or is_multicast or is_unspecified`.
3. Implement `fetch_url_safely(url: str, timeout_sec: int) -> tuple[str, str]`: use `httpx.Client(timeout=timeout_sec, follow_redirects=False)`. Loop `for hop in range(MAX_REDIRECTS + 1)`: call `validate_safe_url(current_url)`; stream `GET`; if status in `{301, 302, 303, 307, 308}`, read `Location`, compute `current_url = urljoin(current_url, location)`, raise `ValueError("too_many_redirects")` if `hop == MAX_REDIRECTS`, and continue loop (next hop re-runs `validate_safe_url`!). On 2xx, read chunks counting bytes and abort raising `ValueError("response_too_large")` if `> MAX_RESPONSE_BYTES`. Parse `<title>` and visible text with BeautifulSoup after decomposing `script`, `style`, `noscript`.
4. Implement `extract_link_job(db_path, timeout_sec, link_id)`: on success update `title`, `extracted_text`, `status='done'`, `error_message=None`; on any exception set `status='extraction_failed'`, `error_message=str(exc)[:500]`; always update `updated_at` and call `rebuild_card_fts(conn, card_id)`.
5. In `backend/app/routers/links.py`, implement all 4 endpoints from `docs/SPEC_API.md`. `POST` saves immediately (`status='pending'`) and queues `extract_link_job`. `PATCH` updates `title`/`fallback_notes` and calls `rebuild_card_fts`. `POST /refetch` resets `status='pending'` and queues `extract_link_job`. `DELETE` deletes row and calls `rebuild_card_fts`. Register `links.router` in `backend/app/main.py`.
6. Write `backend/tests/test_links.py` mocking DNS/HTTP to verify: `127.0.0.1`, `192.168.1.1`, `169.254.169.254`, `::1`, `file:///etc/passwd` all fail with `extraction_failed`; a public URL returning `302 Location: http://127.0.0.1:8000/secret` is blocked BEFORE requesting the redirect target; 6 redirects fail; >5 MB stream aborts; `fallback_notes` is immediately searchable via `GET /api/cards?q=...`; `DELETE /api/links/{id}` purges link text from `cards_fts`.

## Acceptance Criteria
- [ ] Every redirect hop passes `validate_safe_url` before any HTTP request is issued to it.
- [ ] Initial private/loopback/link-local IPs and >5 MB bodies fail safely with `status='extraction_failed'`.
- [ ] Editing `fallback_notes` updates `cards_fts`; deleting a link removes its text from `cards_fts`.

## Verification Commands (Cumulative)
```bash
cd backend && pytest && ruff check .
```

## Stop & Escalation Rule (NIM 128B Loop Guard)
- If verification fails twice with the same error, or a required symbol/file is missing, STOP and report the exact error output instead of retrying blindly.
