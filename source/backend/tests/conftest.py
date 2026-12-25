import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import init_db
from app.main import app


@pytest.fixture
def client(clean_db):
    """TestClient backed by the temporary database prepared by clean_db."""
    settings = Settings()
    settings.db_path = clean_db
    settings.data_dir = clean_db.parent
    settings.media_dir = clean_db.parent / "media"
    settings.thumbs_dir = clean_db.parent / "media" / "thumbs"
    settings.ensure_data_dirs()
    init_db(settings)
    app.dependency_overrides[Settings] = lambda: settings
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(Settings, None)
