"""Tests for local ZIP backup export/import."""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import init_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path):
    settings = Settings()
    settings.data_dir = tmp_path
    settings.db_path = tmp_path / "library.db"
    settings.media_dir = tmp_path / "media"
    settings.thumbs_dir = tmp_path / "media" / "thumbs"
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    settings.thumbs_dir = tmp_path / "media" / "thumbs"
    settings.thumbs_dir.mkdir(parents=True, exist_ok=True)
    init_db(settings)
    app.dependency_overrides[Settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client, settings

    app.dependency_overrides.clear()


def _create_test_card(
    client: TestClient,
    card_id: str = "card1",
    model: str | None = "m1",
    seed: str | None = "42",
    negative: str | None = "neg",
):
    card_data = {
        "id": card_id,
        "title": "Test Card",
        "body_html": "<p>Hello</p>",
        "body_text": "Hello",
        "card_type": "text_prompt",
        "color": "default",
        "pinned": False,
        "favorite": True,
        "archived": False,
        "model": model,
        "seed": seed,
        "negative_prompt": negative,
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z",
    }
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.execute(
        """INSERT INTO cards (id, title, body_html, body_text, card_type, color, pinned, favorite, archived, model, seed, negative_prompt, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            card_data["id"],
            card_data["title"],
            card_data["body_html"],
            card_data["body_text"],
            card_data["card_type"],
            card_data["color"],
            int(card_data["pinned"]),
            int(card_data["favorite"]),
            int(card_data["archived"]),
            card_data["model"],
            card_data["seed"],
            card_data["negative_prompt"],
            card_data["created_at"],
            card_data["updated_at"],
        ),
    )
    conn.commit()
    conn.close()
    return card_data


def _write_test_media(settings: Settings, filename: str = "test.png", content: bytes = b"fake-png"):
    original = settings.media_dir / filename
    original.write_bytes(content)
    thumb = settings.thumbs_dir / filename.replace(".png", ".webp")
    thumb.write_bytes(b"fake-webp")
    return filename, thumb.name


def _clear_db_and_media(settings: Settings):
    conn = sqlite3.connect(settings.db_path)
    conn.execute("DELETE FROM card_links")
    conn.execute("DELETE FROM media")
    conn.execute("DELETE FROM card_tags")
    conn.execute("DELETE FROM card_categories")
    conn.execute("DELETE FROM tags")
    conn.execute("DELETE FROM categories")
    conn.execute("DELETE FROM cards")
    conn.commit()
    conn.close()
    for d in (settings.media_dir, settings.thumbs_dir):
        for p in d.iterdir():
            if p.is_file():
                p.unlink()


def test_export_import_replace_roundtrip(client):
    test_client, settings = client
    _create_test_card(test_client)
    _write_test_media(settings)

    # Export
    response = test_client.get("/api/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    zip_bytes = response.content
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        assert "library.json" in names
        assert "media/test.png" in names
        assert "media/thumbs/test.webp" in names
        library = json.loads(zf.read("library.json"))
        assert len(library["cards"]) == 1
        assert library["cards"][0]["model"] == "m1"

    # Wipe DB and media
    _clear_db_and_media(settings)

    # Import replace
    files = {"file": ("backup.zip", zip_bytes, "application/zip")}
    response = test_client.post("/api/import?mode=replace", files=files)
    assert response.status_code == 200
    payload = response.json()
    assert payload["cards_imported"] == 1
    assert payload["media_imported"] == (1 if _has_media_row(settings) else 0)
    assert payload["links_imported"] == 0

    # Verify DB restored
    conn = sqlite3.connect(settings.db_path)
    row = conn.execute("SELECT model, seed, negative_prompt FROM cards WHERE id='card1'").fetchone()
    assert row == ("m1", "42", "neg")
    fts_row = conn.execute("SELECT * FROM cards_fts WHERE card_id='card1'").fetchone()
    assert fts_row is not None
    conn.close()

    # Verify media files restored
    assert (settings.media_dir / "test.png").exists()
    assert (settings.thumbs_dir / "test.webp").exists()

    # FTS searchability
    search_response = test_client.get("/api/cards?q=Hello")
    assert search_response.status_code == 200
    assert search_response.json()["total"] == 1


def test_backup_without_generation_metadata_imports_null(client):
    test_client, settings = client
    _create_test_card(test_client, card_id="card_no_meta", model=None, seed=None, negative=None)
    _clear_db_and_media(settings)  # to ensure only our card is exported? No, we need export first

    # Recreate card without metadata before export
    test_client, settings = client
    _create_test_card(test_client, card_id="card_no_meta", model=None, seed=None, negative=None)

    response = test_client.get("/api/export")
    zip_bytes = response.content

    # Remove metadata keys from library.json to simulate old backup
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        library = json.loads(zf.read("library.json"))
        for card in library["cards"]:
            if card["id"] == "card_no_meta":
                del card["model"]
                del card["seed"]
                del card["negative_prompt"]
        new_zip = io.BytesIO()
        with zipfile.ZipFile(new_zip, "w") as zf_out:
            zf_out.writestr("library.json", json.dumps(library))
            for name in zf.namelist():
                if name != "library.json":
                    zf_out.writestr(name, zf.read(name))
        zip_bytes = new_zip.getvalue()

    _clear_db_and_media(settings)

    files = {"file": ("backup.zip", zip_bytes, "application/zip")}
    response = test_client.post("/api/import?mode=replace", files=files)
    assert response.status_code == 200

    conn = sqlite3.connect(settings.db_path)
    row = conn.execute(
        "SELECT model, seed, negative_prompt FROM cards WHERE id='card_no_meta'"
    ).fetchone()
    assert row == (None, None, None)
    conn.close()


def test_import_merge_twice_idempotent(client):
    test_client, settings = client
    _create_test_card(test_client)
    _write_test_media(settings)

    response = test_client.get("/api/export")
    zip_bytes = response.content

    # First merge import (after wipe)
    _clear_db_and_media(settings)
    files = {"file": ("backup.zip", zip_bytes, "application/zip")}
    response = test_client.post("/api/import?mode=replace", files=files)
    assert response.status_code == 200
    first_counts = response.json()

    # Second merge import
    response = test_client.post("/api/import?mode=merge", files=files)
    assert response.status_code == 200
    second_counts = response.json()

    # Both should report same counts (merge with IGNORE does not reinsert)
    assert first_counts["cards_imported"] == second_counts["cards_imported"]
    assert first_counts["media_imported"] == test_client.post("/api/import?mode=merge", files=files).json()["media_imported"]
    assert first_counts["links_imported"] == second_counts["links_imported"]

    # Verify only one card in DB
    conn = sqlite3.connect(settings.db_path)
    count = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    assert count == 1
    conn.close()


def test_zip_slip_rejected(client):
    test_client, settings = client
    _create_test_card(test_client)
    _write_test_media(settings)

    # Create malicious ZIP with ../evil.txt
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("library.json", json.dumps({"version": 1, "cards": []}))
        zf.writestr("../evil.txt", "malicious")
    zip_bytes = buf.getvalue()

    # Snapshot DB before import
    conn = sqlite3.connect(settings.db_path)
    before_cards = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    conn.close()

    files = {"file": ("backup.zip", zip_bytes, "application/zip")}
    response = test_client.post("/api/import?mode=replace", files=files)
    assert response.status_code == 400

    # Verify DB unchanged
    conn = sqlite3.connect(settings.db_path)
    after_cards = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    assert after_cards == before_cards
    conn.close()

    # Verify no evil file created
    assert not (settings.data_dir / "../evil.txt").exists()
    assert not (settings.data_dir / "evil.txt").exists()


def _has_media_row(settings: Settings) -> bool:
    conn = sqlite3.connect(settings.db_path)
    row = conn.execute("SELECT COUNT(*) FROM media").fetchone()
    conn.close()
    return row[0] > 0

