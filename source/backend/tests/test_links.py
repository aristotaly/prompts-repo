from __future__ import annotations

import socket
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.link_service import fetch_url_safely, validate_safe_url


@pytest.fixture
def client():
    return TestClient(app)


def _mock_getaddrinfo(host, port, type=None):
    # Behave like the real resolver: IP literals resolve to themselves, names to a public IP.
    import ipaddress
    try:
        ipaddress.ip_address(host)
        resolved = host
    except ValueError:
        resolved = "93.184.216.34"
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (resolved, port))]


class TestValidateSafeUrl:
    @pytest.mark.parametrize(
        "url",
        [
            "http://127.0.0.1:8000",
            "http://192.168.1.1",
            "http://169.254.169.254",
            "http://[::1]",
            "file:///etc/passwd",
        ],
    )
    def test_blocks_private_and_bad_scheme(self, url):
        with pytest.raises(ValueError):
            validate_safe_url(url)

    def test_allows_public_url(self):
        with patch("socket.getaddrinfo", side_effect=_mock_getaddrinfo):
            validate_safe_url("https://example.com")


class TestRedirectSafety:
    def test_initial_blocked(self):
        with patch("socket.getaddrinfo", side_effect=_mock_getaddrinfo):
            with pytest.raises(ValueError):
                validate_safe_url("http://127.0.0.1")

    def test_302_redirect_hop_blocked(self):
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.status_code = 302
        mock_response.headers = {"location": "http://127.0.0.1:8000/secret"}
        mock_client.get.return_value = mock_response

        with patch("socket.getaddrinfo", side_effect=_mock_getaddrinfo):
            with patch("httpx.Client", return_value=mock_client):
                with pytest.raises(ValueError, match="ssrf_blocked"):
                    fetch_url_safely("https://public.example", 10.0)

    def test_max_redirects_fail(self):
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.status_code = 302
        mock_response.headers = {"location": "https://public.example/next"}
        mock_client.get.return_value = mock_response

        with patch("socket.getaddrinfo", side_effect=_mock_getaddrinfo):
            with patch("httpx.Client", return_value=mock_client):
                with pytest.raises(ValueError, match="too_many_redirects"):
                    fetch_url_safely("https://public.example/start", 10.0)

    def test_oversized_body_aborts(self):
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.iter_bytes.return_value = iter([b"x" * (5 * 1024 * 1024 + 1)])
        mock_response.headers = {}
        mock_client.get.return_value = mock_response

        with patch("socket.getaddrinfo", side_effect=_mock_getaddrinfo):
            with patch("httpx.Client", return_value=mock_client):
                with pytest.raises(ValueError, match="response_too_large"):
                    fetch_url_safely("https://public.example", 10.0)

