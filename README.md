# Prompt Library

A self-hosted, Google Keep-style library for prompts, notes, and images. It runs as a single Docker container (FastAPI backend serving a React + Vite single-page app), stores everything in a local SQLite database, and works well on phones as an installable web app (PWA).

A fresh install starts with an **empty library (0 cards)**. No database, uploaded media, or sample cards are shipped with this repository or the Docker image.

## Screenshots

| Dark mode | Light mode | Overflow menu |
| :---: | :---: | :---: |
| ![Dark mode masonry board](docs/screenshots/keep-dark.png) | ![Light mode masonry board](docs/screenshots/keep-light.png) | ![Overflow menu with sort, filters, theme, and backup](docs/screenshots/keep-menu.png) |

The screenshots show generic example cards only.

## Features

- **Google Keep-style masonry board** with separate **Pinned** and **Others** sections.
- **Pinning** cards to keep them at the top.
- **Categories** shown as filter chips, with a category dropdown that includes **+ Create** for adding a new category inline.
- **Tags** on cards, shown on each tile.
- **9 Keep card colors**: default, coral, peach, sand, mint, sage, fog, storm, and dusk, plus a **random color for new cards** toggle.
- **Dark and light themes**, switchable from the overflow menu.
- **Images**: paste from the clipboard (desktop and mobile) or upload; thumbnails are generated automatically, and optional OCR extracts text from images so it becomes searchable.
- **Full-text search** (SQLite FTS5) across titles, bodies, tags, categories, OCR text, and link text, plus sorting, date-range, starred-only, and archived filters.
- **Archive** cards instead of deleting them; permanent delete asks for confirmation.
- **Links**: attach URLs to a card and extract their text for search.
- **Generation metadata**: optional model, seed, and negative-prompt fields for image-generation prompts.
- **Backup and restore**: export the whole library as a ZIP and import it back (merge or replace).
- **PWA / mobile support**: web manifest, service worker, installable to the home screen, and a layout tuned for phones.
- **Keyboard shortcuts** on desktop.

## Quick Start with the published Docker image

Requires Docker.

```bash
docker run -d --name prompts-repo --restart unless-stopped \
  -p 8001:8001 \
  -v ./data:/data \
  -e DATA_DIR=/data \
  ghcr.io/aristotaly/prompts-repo:latest
```

Then open http://localhost:8001.

- `-v ./data:/data` keeps the SQLite database (`library.db`) and uploaded media in the host folder `./data`, so your cards survive container rebuilds and image updates.
- On Windows PowerShell, replace `./data` with `"${PWD}/data"`.
- If the image cannot be pulled anonymously, the GHCR package may still be private; the repository owner can make the package public in its GitHub package settings.

Stop and remove the container (your data stays in `./data`):

```bash
docker rm -f prompts-repo
```

## Quick Start with Docker Compose (build from source)

```bash
git clone https://github.com/aristotaly/prompts-repo.git
cd prompts-repo
docker compose up -d --build
```

`docker-compose.yml` builds the image from the `Dockerfile`, mounts `./data:/data` for persistence, sets `DATA_DIR=/data`, and restarts the container unless stopped. As committed, it publishes the port on loopback only (`127.0.0.1:8001`), which suits running behind a local reverse proxy such as Tailscale Serve. To reach it from other devices on your LAN directly, change the port mapping to `"8001:8001"`.

Useful commands:

```bash
docker compose logs -f      # follow logs
docker compose down         # stop (data in ./data is kept)
docker compose up -d --build  # rebuild after code changes
```

## Local development

Requirements: Python 3.11+ and Node.js 22+.

### Backend (FastAPI)

```bash
cd source/backend
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install .
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

The API is served at http://127.0.0.1:8001, with interactive docs at http://127.0.0.1:8001/docs. By default the backend stores its data in `./data` relative to the working directory; set `DATA_DIR` to choose another folder.

OCR is optional. If the Tesseract binary is not installed, image upload still works and OCR is simply marked as failed.

### Frontend (Vite)

In a second terminal:

```bash
cd source/frontend
npm ci
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` and `/media` to the backend on port 8001.

To serve the built frontend from the backend, run `npm run build` in `source/frontend`; the backend serves `source/frontend/dist` when it exists.

## Configuration

The backend reads these environment variables (see `source/backend/app/config.py`):

| Variable | Default | Description |
| --- | --- | --- |
| `DATA_DIR` | `./data` | Folder for `library.db` and the `media/` folder. Docker sets `/data`. |
| `APP_HOST` | `127.0.0.1` | Bind host used by tooling; the Docker image starts uvicorn on `0.0.0.0`. |
| `APP_PORT` | `8000` | Port used by tooling; the Docker image listens on `8001`. |
| `CORS_ORIGINS` | empty | Comma-separated list of exact allowed origins. Wildcards are rejected. |
| `CORS_ORIGIN_REGEX` | browser-extension origins | Regex of allowed origins, defaulting to `chrome-extension://` and `moz-extension://` origins. |
| `MAX_UPLOAD_MB` | `15` | Maximum upload size per image, in MB. |
| `LINK_TIMEOUT_SEC` | `10` | Timeout for fetching attached links. |
| `UNATTACHED_MEDIA_TTL_HOURS` | `24` | Uploaded images never attached to a card are cleaned up after this many hours. |

There is no built-in authentication. Keep the app on a trusted network or behind an authenticated proxy if you expose it.

## Running tests

Backend:

```bash
cd source/backend
python -m pytest
python -m ruff check .
```

Frontend:

```bash
cd source/frontend
npm test
npm run typecheck
npm run lint
```

## Project layout

```
.
├── Dockerfile                 # Multi-stage build: Vite frontend + FastAPI runtime
├── docker-compose.yml         # Container with persistent ./data:/data volume
├── .dockerignore
├── .github/workflows/         # Builds and publishes ghcr.io/aristotaly/prompts-repo
├── docs/screenshots/          # README screenshots (generic example cards)
├── source/
│   ├── backend/               # FastAPI app, SQLite schema, services, tests
│   ├── frontend/              # React + Vite PWA, components, tests
│   └── docs/                  # API specification
├── specs/                     # Phase-by-phase build specifications
└── tools/                     # Helper scripts and portable-skill-factory (MIT)
```

Runtime data (`data/`), local backups (`backup_before_*/`), dependencies, and build output are excluded through `.gitignore`.

## License

No license file is included for the application code yet. `tools/portable-skill-factory` is a vendored copy of [kfirs/portable-skill-factory](https://github.com/kfirs/portable-skill-factory) and keeps its own MIT license.
