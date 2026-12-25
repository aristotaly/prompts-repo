from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.db import current_settings
from app.services.backup_service import export_library_zip, import_library_zip

router = APIRouter(prefix="/api", tags=["backup"])


@router.get("/export")
def export_backup() -> Response:
    settings = current_settings()
    settings.ensure_data_dirs()
    data = export_library_zip(settings)
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="library-backup.zip"'},
    )


@router.post("/import")
async def import_backup(
    file: UploadFile = File(...),
    mode: str = Query(default="merge"),
) -> dict:
    if mode not in ("merge", "replace"):
        raise HTTPException(status_code=400, detail="invalid_mode")
    zip_bytes = await file.read()
    settings = current_settings()
    try:
        return import_library_zip(settings, zip_bytes, mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
