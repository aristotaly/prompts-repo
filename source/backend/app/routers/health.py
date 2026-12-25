from __future__ import annotations

import shutil

from fastapi import APIRouter

from app.db import get_connection
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse)
def health() -> dict:
    db_status = "ok"
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception:
        db_status = "error"
    return {
        "status": "ok",
        "db": db_status,
        "tesseract_available": shutil.which("tesseract") is not None,
    }
