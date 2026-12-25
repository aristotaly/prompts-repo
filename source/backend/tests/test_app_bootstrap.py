"""Tests for HTML sanitizer parity (R1), CORS headers, and /api/health bootstrap."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.sanitizer import sanitize_html


def _cors_headers(origin: str):
    client = TestClient(app)
    return client.options(
        "/api/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_xss_script_stripped():
    clean, text = sanitize_html("<script>alert(1)</script>")
    assert "<script" not in clean
    assert "alert" not in clean
    assert text == ""


def test_img_onerror_dropped_data_media_id_kept():
    raw = '<img src=x onerror=alert(1) data-media-id="m1">'
    clean, _ = sanitize_html(raw)
    assert "onerror" not in clean
    assert 'data-media-id="m1"' in clean
    assert "src=x" in clean


def test_javascript_href_dropped():
    clean, _ = sanitize_html('<a href="javascript:alert(1)">x</a>')
    assert "href" not in clean
    assert clean.strip() == "<a>x</a>"


def test_https_href_gets_rel():
    clean, _ = sanitize_html('<a href="https://example.com">ok</a>')
    assert 'href="https://example.com"' in clean
    assert 'rel="noopener noreferrer"' in clean


def test_relative_img_src_kept():
    clean, html = sanitize_html('<img src="/media/a.png" data-media-id="a">')
    assert 'src="/media/a.png"' in clean
    assert 'data-media-id="a"' in clean


def test_cors_exact_origin_allowed(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://trusted.example.com")
    client = TestClient(app)
    resp = client.get(
        "/api/health",
        headers={"Origin": "https://trusted.example.com"},
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "https://trusted.example.com"


def test_cors_regex_extension_allowed():
    client = TestClient(app)
    for origin in ("chrome-extension://abcdefghij", "moz-extension://xyz"):
        resp = client.options(
            "/api/health",
            headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
        )
        assert resp.status_code == 200
        assert resp.headers["access-control-allow-origin"] == origin


def test_cors_evil_denied():
    client = TestClient(app)
    resp = client.options(
        "/api/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in resp.headers


def test_health_endpoint():
    client = TestClient(app)
    resp = client.get("/api/health")
    body = resp.json()
    assert set(body.keys()) == {"status", "db", "tesseract_available"}
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["tesseract_available"] is False

