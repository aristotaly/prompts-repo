from pathlib import Path

from pydantic import Field, PrivateAttr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    data_dir: Path = Path("./data")
    cors_origins: str = ""
    cors_origin_regex: str = r"^(chrome|moz)-extension://[a-zA-Z0-9-]+$"
    max_upload_mb: int = 15
    link_timeout_sec: int = 10
    unattached_media_ttl_hours: int = Field(default=24, ge=1)

    _db_path_override: Path | None = PrivateAttr(default=None)
    _media_dir_override: Path | None = PrivateAttr(default=None)
    _thumbs_dir_override: Path | None = PrivateAttr(default=None)

    @property
    def db_path(self) -> Path:
        if self._db_path_override is not None:
            return self._db_path_override
        return self.data_dir / "library.db"

    @db_path.setter
    def db_path(self, value: Path | str) -> None:
        self._db_path_override = Path(value)

    @property
    def media_dir(self) -> Path:
        if self._media_dir_override is not None:
            return self._media_dir_override
        return self.data_dir / "media"

    @media_dir.setter
    def media_dir(self, value: Path | str) -> None:
        self._media_dir_override = Path(value)

    @property
    def thumbs_dir(self) -> Path:
        if self._thumbs_dir_override is not None:
            return self._thumbs_dir_override
        return self.media_dir / "thumbs"

    @thumbs_dir.setter
    def thumbs_dir(self, value: Path | str) -> None:
        self._thumbs_dir_override = Path(value)

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        for origin in origins:
            if "*" in origin:
                raise ValueError("wildcard origins are not allowed in CORS origins")
        return origins

    def ensure_data_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)


def ensure_data_dirs(settings: "Settings | None" = None) -> None:
    """Module-level helper: create data/media/thumb dirs for the given (or default) settings."""
    (settings or Settings()).ensure_data_dirs()


def get_settings() -> "Settings":
    """Return the active settings (honors test overrides of ``Settings``)."""
    from app.db import current_settings

    return current_settings()
