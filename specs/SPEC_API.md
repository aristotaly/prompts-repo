# Shared Contract: Schema, DTOs, REST Endpoints, Security & Tokens

## 1. Flat SQLite Schema (`{DATA_DIR}/library.db`)
- `schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)`
- `cards(id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', body_html TEXT NOT NULL DEFAULT '', body_text TEXT NOT NULL DEFAULT '', card_type TEXT NOT NULL DEFAULT 'general', color TEXT NOT NULL DEFAULT 'default', pinned INTEGER NOT NULL DEFAULT 0, favorite INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0, model TEXT DEFAULT NULL, seed TEXT DEFAULT NULL, negative_prompt TEXT DEFAULT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`
  - Optional image-generation metadata (`model`, `seed`, `negative_prompt`): nullable flat `TEXT`; `NULL` when unset. Blank/whitespace-only input is stored as `NULL`. `seed` is free text (keeps leading zeros).
  - `card_type`: `'general' | 'text_prompt' | 'image_prompt' | 'link' | 'image'`
  - `color`: `'default' | 'coral' | 'peach' | 'sand' | 'mint' | 'sage' | 'fog' | 'storm' | 'dusk'`
  - Timestamps: ISO-8601 UTC string (`YYYY-MM-DDTHH:MM:SSZ`).
- `categories(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL)`
- `card_categories(card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE, category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE, PRIMARY KEY (card_id, category_id))`
- `tags(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL)`
- `card_tags(card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE, tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE, PRIMARY KEY (card_id, tag_id))`
- `media(id TEXT PRIMARY KEY, card_id TEXT REFERENCES cards(id) ON DELETE CASCADE, filename TEXT NOT NULL, thumb_filename TEXT NOT NULL, mime_type TEXT NOT NULL, size_bytes INTEGER NOT NULL, ocr_status TEXT NOT NULL DEFAULT 'pending', ocr_text TEXT NOT NULL DEFAULT '', ocr_error TEXT DEFAULT NULL, created_at TEXT NOT NULL)`
  - `ocr_status`: `'pending' | 'done' | 'failed'`
  - Unattached media (`media.card_id IS NULL`) older than `UNATTACHED_MEDIA_TTL_HOURS` (default `24`) is deleted (DB row + original + thumb file) on backend startup and during card save/delete cleanup.
- `card_links(id TEXT PRIMARY KEY, card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE, url TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', extracted_text TEXT NOT NULL DEFAULT '', fallback_notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', error_message TEXT DEFAULT NULL, source TEXT NOT NULL DEFAULT 'manual', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`
  - `status`: `'pending' | 'done' | 'extraction_failed'`; `source`: `'manual' | 'auto'`
- `cards_fts` (7 columns, exact order):
  - `CREATE VIRTUAL TABLE cards_fts USING fts5(card_id UNINDEXED, title, tags, categories, body_text, ocr_text, link_text, tokenize='unicode61');`
  - **7-argument BM25 weights:** `bm25(cards_fts, 0.0, 10.0, 6.0, 5.0, 2.0, 2.0, 1.5)` (`ASC` = best first).
  - Generation metadata is searchable WITHOUT new FTS columns: `rebuild_card_fts` appends non-null `model`, `seed`, `negative_prompt` (space-joined) to the indexed `body_text` value. Column count stays 7 and `bm25(...)` stays 7 arguments.

## 2. Shared DTO Schemas (Exact Field Names & Types)
- `HealthResponse`: `{status: "ok", db: "ok", tesseract_available: bool}`
- `MediaItem`: `{id: str, card_id: str | None, filename: str, thumb_filename: str, url: str, thumb_url: str, mime_type: str, size_bytes: int, ocr_status: "pending"|"done"|"failed", ocr_text: str, ocr_error: str | None, created_at: str}`
- `CardLink`: `{id: str, card_id: str, url: str, title: str, extracted_text: str, fallback_notes: str, status: "pending"|"done"|"extraction_failed", error_message: str | None, source: "manual"|"auto", created_at: str, updated_at: str}`
- `CardSummary` (`GET /api/cards` `items[]` — excludes `body_html`, `media`, `links`):
  - `{id: str, title: str, body_text: str, body_preview: str, card_type: str, color: str, pinned: bool, favorite: bool, archived: bool, categories: list[str], tags: list[str], thumb_url: str | None, media_count: int, link_count: int, model: str | None, seed: str | None, negative_prompt: str | None, created_at: str, updated_at: str}` (`body_preview` = first 240 chars of `body_text`).
- `CardDetail` (`POST /api/cards`, `GET /api/cards/{id}`, `PATCH /api/cards/{id}` — superset of `CardSummary`):
  - All `CardSummary` fields PLUS `{body_html: str, media: list[MediaItem], links: list[CardLink]}`.
- `CardListResponse`: `{items: list[CardSummary], total: int}`
- `CardCreate` (JSON body): `{title?: str = "", body_html?: str = "", card_type?: str = "general", color?: str = "default", pinned?: bool = False, favorite?: bool = False, archived?: bool = False, model?: str | None = None, seed?: str | None = None, negative_prompt?: str | None = None, categories?: list[str] = [], tags?: list[str] = []}`
- `CardUpdate` (JSON body, all optional): `{title?: str, body_html?: str, card_type?: str, color?: str, pinned?: bool, favorite?: bool, archived?: bool, model?: str | None, seed?: str | None, negative_prompt?: str | None, categories?: list[str], tags?: list[str]}`
  - For `model`, `seed`, `negative_prompt` in `CardUpdate`: omitted = unchanged; `null` or blank string = clear to `NULL`.
- `FacetsResponse`: `{categories: list[str], tags: list[str]}`
- `LinkCreate` (JSON body): `{url: str}`
- `LinkUpdate` (JSON body, all optional): `{title?: str, fallback_notes?: str}`
- `ImportResponse`: `{mode: "merge"|"replace", cards_imported: int, media_imported: int, links_imported: int}`

## 3. REST Endpoint & Parameter Location Contract (Relative URLs)
| Method & Path | Path | Query | Multipart Form | JSON Body | Response (Status) |
| --- | --- | --- | --- | --- | --- |
| `GET /api/health` | — | — | — | — | `HealthResponse` (200) |
| `GET /api/cards` | — | `q`, `categories`, `tags`, `archived` (`0\|1`, def `0`), `favorite` (`0\|1`), `date_field` (`created_at\|updated_at`, def `updated_at`), `date_from` (`YYYY-MM-DD`), `date_to` (`YYYY-MM-DD`), `sort` (`updated_desc\|created_desc\|created_asc\|title_asc`, def `updated_desc`) | — | — | `CardListResponse` (200) |
| `POST /api/cards` | — | — | — | `CardCreate` | `CardDetail` (201) |
| `GET /api/cards/{id}` | `id` | — | — | — | `CardDetail` (200) |
| `PATCH /api/cards/{id}` | `id` | — | — | `CardUpdate` | `CardDetail` (200) |
| `DELETE /api/cards/{id}` | `id` | — | — | — | Empty (204) |
| `GET /api/facets` | — | — | — | — | `FacetsResponse` (200) |
| `POST /api/media` | — | — | `file` (req), `card_id` (opt) | — | `MediaItem` (201) |
| `POST /api/media/{id}/retry-ocr` | `id` | — | — | — | `MediaItem` (200) |
| `GET /media/{filename}` | `filename` | — | — | — | Binary image (200) |
| `GET /media/thumbs/{filename}` | `filename` | — | — | — | Binary WebP (200) |
| `POST /api/cards/{id}/links` | `id` | — | — | `LinkCreate` | `CardLink` (201) |
| `PATCH /api/links/{id}` | `id` | — | — | `LinkUpdate` | `CardLink` (200) |
| `POST /api/links/{id}/refetch` | `id` | — | — | — | `CardLink` (200) |
| `DELETE /api/links/{id}` | `id` | — | — | — | Empty (204) |
| `GET /api/export` | — | — | — | — | `application/zip` (200) |
| `POST /api/import` | — | `mode` (`merge\|replace`, def `merge`) | `file` (ZIP, req) | — | `ImportResponse` (200) |

## 4. Shared HTML Sanitization Allowlist (`nh3` + `DOMPurify` 1:1 Parity)
- **Allowed Tags (15):** `a`, `b`, `blockquote`, `br`, `code`, `div`, `em`, `i`, `img`, `li`, `ol`, `p`, `pre`, `strong`, `ul`
- **Allowed Attributes:** `img`: `src`, `alt`, `data-media-id`; `a`: `href`, `title`, `target`
- **Link `rel` Policy:** Backend calls `nh3.clean(..., link_rel="noopener noreferrer")` (omit `"rel"` from `attributes["a"]`). Frontend uses `DOMPurify` hook setting `rel="noopener noreferrer"` on every `<a>`.
- **Allowed URL Schemes:** `http`, `https`, and root-relative `/...` paths only. Block `javascript:`, `vbscript:`, `data:`, `file:`, `ftp:`.

## 5. Theme & Card Color Tokens
- **Light (`[data-theme="light"]`):** `--bg: #f6f6f8`, `--card: #ffffff`, `--border: #dfdfe5`, `--accent: #0667d8`, `--text: #18181b`, `--muted: #64646e`
- **Dark (`[data-theme="dark"]`):** `--bg: #101012`, `--card: #202023`, `--border: #353538`, `--accent: #65adff`, `--text: #f4f4f5`, `--muted: #a1a1aa`
- **Card Tints (`light` / `dark`):**
  - `default`: `#ffffff` / `#202023` | `coral`: `#faafa8` / `#5c2b29` | `peach`: `#f39f76` / `#614a19`
  - `sand`: `#fff8b8` / `#635d19` | `mint`: `#e2f6d3` / `#345920` | `sage`: `#b4ddd3` / `#16504b`
  - `fog`: `#d4e4ed` / `#2d555e` | `storm`: `#aeccdc` / `#1e3a5f` | `dusk`: `#d3bfdb` / `#42275e`
