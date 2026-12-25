from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.config import Settings


@pytest.fixture
def clean_db(tmp_path, monkeypatch):

    db_path = tmp_path / "test.db"
    # (app.db is a module, not a package; the client fixture points Settings at db_path)
    # db_path is a derived property; the client fixture assigns it on a Settings instance
    # Re-import app to pick up new db path is handled by fixture scope in conftest if present.
    yield db_path


def _post(client, payload):
    return client.post("/api/cards", json=payload)


def _patch(client, card_id, payload):
    return client.patch(f"/api/cards/{card_id}", json=payload)


def _fake_fetch(client, *args, **kwargs):
    return SimpleNamespace(
        status_code=200,
        text="<html><head><title>Example Page</title></head><body>Example extracted content</body></html>",
    )


@patch("app.services.link_service.fetch_url_safely", side_effect=_fake_fetch)
def test_auto_detect_new_url(mock_fetch, client):
    resp = _post(client, {"title": "Test", "body_html": "<p>See https://example.com/docs.</p>"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    links = data["links"]
    assert len(links) == 1
    assert links[0]["url"] == "https://example.com/docs"
    assert links[0]["source"] == "auto"
    assert links[0]["status"] == "pending"


@patch("app.services.link_service.fetch_url_safely", side_effect=_fake_fetch)
def test_dedup_on_repeated_save(mock_fetch, client):
    resp = _post(client, {"title": "Test", "body_html": "<p>See https://example.com/docs.</p>"})
    assert resp.status_code == 201
    card_id = resp.json()["id"]

    resp2 = _patch(client, card_id, {"body_html": "<p>See https://example.com/docs.</p>"})
    assert resp2.status_code == 200
    data = resp2.json()
    assert len(data["links"]) == 1
    assert data["links"][0]["url"] == "https://example.com/docs"


@patch("app.services.link_service.fetch_url_safely", side_effect=_fake_fetch)
def test_trailing_punctuation_trimmed(mock_fetch, client):
    resp = _post(
        client, {"title": "Test", "body_html": "<p>Visit https://example.com/page, and more.</p>"}
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert len(data["links"]) == 1
    assert data["links"][0]["url"] == "https://example.com/page"


@patch("app.services.link_service.fetch_url_safely", side_effect=_fake_fetch)
def test_extracted_text_searchable(mock_fetch, client):
    # Allow background task to run synchronously for test determinism.
    resp = _post(client, {"title": "Test", "body_html": "<p>See https://example.com/docs.</p>"})
    assert resp.status_code == 201
    card_id = resp.json()["id"]

    # Manually trigger extraction to populate FTS (background tasks may not run in TestClient).
    from app.services.link_service import extract_link_job

    extract_link_job(Settings().db_path, Settings().link_timeout_sec, resp.json()["links"][0]["id"])

    resp2 = client.get("/api/cards?q=Example%20extracted%20content")
    assert resp2.status_code == 200
    ids = [item["id"] for item in resp2.json()["items"]]
    assert card_id in ids


@patch("app.services.link_service.fetch_url_safely", side_effect=_fake_fetch)
def test_manual_links_preserved_on_empty_body(mock_fetch, client):
    # Create a manual link first.
    resp = _post(client, {"title": "Test", "body_html": "<p>Hello</p>"})
    assert resp.status_code == 201
    card_id = resp.json()["id"]

    manual = client.post(f"/api/cards/{card_id}/links", json={"url": "https://manual.example.com/"})
    assert manual.status_code == 201, manual.text

    # Replace body with empty text; manual link must remain.
    resp2 = _patch(client, card_id, {"body_html": ""})
    assert resp2.status_code == 200, resp2.text
    data = resp2.json()
    urls = [l["url"] for l in data["links"]]
    assert "https://manual.example.com/" in urls
    assert all(
        l["source"] == "manual" for l in data["links"] if l["url"] == "https://manual.example.com/"
    )
