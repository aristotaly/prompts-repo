import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def _make_png() -> bytes:
    import io

    from PIL import Image

    img = Image.new("RGB", (10, 10), color="red")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def client() -> TestClient:
    settings = Settings()
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    return TestClient(app)


def _upload(client: TestClient, data: bytes, mime: str = "image/png", card_id: str | None = None):
    files = {"file": ("test.png", data, mime)}
    form = {}
    if card_id is not None:
        form["card_id"] = card_id
    return client.post("/api/media", files=files, data=form)

