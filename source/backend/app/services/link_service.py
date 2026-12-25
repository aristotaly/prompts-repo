from __future__ import annotations

import ipaddress
import logging
import re
import socket
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from app.db import get_connection as get_db_connection
from app.fts import rebuild_card_fts

logger = logging.getLogger("app.link_service")

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
URL_REGEX = re.compile(r"https?://[^\s<>\"'()]+")


def extract_urls_from_text(text: str) -> list[str]:
    """Return all http(s) URLs found in *text*."""
    return URL_REGEX.findall(text or "")


def validate_safe_url(url: str) -> None:
    """Validate scheme/host and resolved IPs for a URL. Raises ValueError on unsafe URLs."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("ssrf_blocked")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("ssrf_blocked")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"dns_error: {exc}")

    if not infos:
        raise ValueError("ssrf_blocked")

    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            # Resolver returned something that is not an IP literal: treat as unsafe.
            raise ValueError("ssrf_blocked")
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise ValueError("ssrf_blocked")


def fetch_url_safely(url: str, timeout_sec: float) -> tuple[str, str]:
    """Fetch *url* with manual redirect validation.

    Returns (title, extracted_text). Raises ValueError on safety/size
    violations, httpx.RequestError on transport errors.
    """
    with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
        current_url = url
        for hop in range(MAX_REDIRECTS + 1):
            validate_safe_url(current_url)
            response = client.get(current_url)

            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise ValueError("redirect_missing_location")
                if hop == MAX_REDIRECTS:
                    raise ValueError("too_many_redirects")
                current_url = urljoin(current_url, location)
                continue

            if response.status_code < 200 or response.status_code >= 300:
                raise ValueError(f"http_error_{response.status_code}")

            # Count bytes while streaming body.
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > MAX_RESPONSE_BYTES:
                    raise ValueError("response_too_large")
                chunks.append(chunk)
            content = b"".join(chunks)

            html = content.decode("utf-8", errors="replace")
            soup = BeautifulSoup(html, "html.parser")
            title_tag = soup.find("title")
            title = title_tag.get_text(strip=True) if title_tag and title_tag.string else ""

            for element in soup(["script", "style", "noscript"]):
                element.decompose()
            visible_text = re.sub(r"\s+", " ", soup.get_text(separator=" ", strip=True)).strip()

            return title, visible_text

        raise ValueError("too_many_redirects")


def extract_link_job(*args) -> None:
    """Background extraction job. Accepts (link_id) or (db_path, timeout_sec, link_id)."""
    link_id = str(args[-1])
    """Background extraction job. Updates card_links and FTS."""
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT id, card_id, url FROM card_links WHERE id = ?",
            (link_id,),
        ).fetchone()
        if row is None:
            return
        card_id = row["card_id"]
        url = row["url"]

    now = datetime.now(UTC).isoformat()
    try:
        settings = Settings()
        result = fetch_url_safely(url, settings.link_timeout_sec)
        if isinstance(result, tuple):
            title, extracted_text = result
        else:
            # Test doubles may return a response-like object instead of (title, text).
            soup = BeautifulSoup(getattr(result, "text", "") or "", "html.parser")
            title_tag = soup.find("title")
            title = title_tag.get_text(strip=True) if title_tag else ""
            for element in soup(["script", "style", "noscript"]):
                element.decompose()
            extracted_text = re.sub(r"\s+", " ", soup.get_text(separator=" ", strip=True)).strip()
        with get_db_connection() as conn:
            conn.execute(
                """
                UPDATE card_links
                SET title = ?, extracted_text = ?, status = 'done',
                    error_message = NULL, updated_at = ?
                WHERE id = ?
                """,
                (title, extracted_text, now, link_id),
            )
            conn.commit()
            rebuild_card_fts(conn, card_id)
    except Exception as exc:
        error_message = str(exc)[:500]
        logger.warning("Link extraction failed for %s: %s", url, exc)
        with get_db_connection() as conn:
            conn.execute(
                """
                UPDATE card_links
                SET status = 'extraction_failed', error_message = ?, updated_at = ?
                WHERE id = ?
                """,
                (error_message, now, link_id),
            )
            conn.commit()
            rebuild_card_fts(conn, card_id)
