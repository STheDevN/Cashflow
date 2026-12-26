"""Settings, Backup v2.0 export/restore, readiness checklist, import logs & audit logs."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from api.deps import biz_as_of, get_db, resolve_active_business
from api.serializers import iso
from src.config.settings import get_production_readiness_issues, get_settings
from src.database.models import Business, User
from src.database.repositories import AuditLogRepository
from src.services.backup_service import BackupService
from src.services.insight_telemetry_service import InsightTelemetryService

router = APIRouter()


@router.get("/readiness")
def get_readiness(ctx: tuple[User, Business] = Depends(resolve_active_business)):
    _user, biz = ctx
    settings = get_settings()
    return {
        "app_env": settings.app_env,
        "db_backend": "sqlite" if settings.is_sqlite else "postgres",
        "storage_backend": settings.effective_storage_backend,
        "ai_provider": settings.active_ai_provider or "local_grounded",
        "ai_model": settings.active_ai_model,
        "ai_consent_external": bool(biz.ai_consent_external),
        "issues": get_production_readiness_issues(settings),
    }


@router.get("/backup/export")
def export_backup(
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    data = BackupService(db).export_workspace_bytes(user.id, biz.id)
    return Response(
        content=data,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="cashflow_iq_backup_v2_{biz_as_of(biz)}.json"'},
    )


@router.post("/backup/restore")
async def restore_backup(
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON backup file.") from exc
    counts = BackupService(db).restore_into_workspace(user.id, biz.id, payload)
    return {"restored": counts}


@router.get("/logs")
def get_logs(
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    _user, biz = ctx
    repo = AuditLogRepository(db)
    imports = repo.list_imports(biz.id)
    audits = repo.list(biz.id, limit=50)
    telemetry = InsightTelemetryService(db).get_summary(_user.id, biz.id)
    return {
        "imports": [
            {
                "id": i.id,
                "created_at": iso(i.created_at),
                "record_type": i.record_type,
                "file_name": i.file_name,
                "total_rows": i.total_rows,
                "imported_rows": i.imported_rows,
                "skipped_rows": i.skipped_rows,
                "error_rows": i.error_rows,
            }
            for i in imports
        ],
        "audits": [
            {
                "id": a.id,
                "created_at": iso(a.created_at),
                "action": a.action,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
            }
            for a in audits
        ],
        "telemetry": telemetry,
    }
