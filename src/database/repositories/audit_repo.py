"""Audit log and CSV import log repository scoped by business_id."""

from __future__ import annotations

import json
from typing import Any

from src.database.models import AuditLog, ImportLog
from src.database.repositories.base import BaseRepository


def _safe_json(data: Any) -> str | None:
    if data is None:
        return None
    return json.dumps(data, default=str, ensure_ascii=False)


class AuditLogRepository(BaseRepository):
    def log(
        self,
        business_id: str,
        *,
        user_id: str | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        before: Any = None,
        after: Any = None,
    ) -> AuditLog:
        entry = AuditLog(
            business_id=business_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before_snapshot=_safe_json(before),
            after_snapshot=_safe_json(after),
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def list(self, business_id: str, limit: int = 100) -> list[AuditLog]:
        return (
            self.db.query(AuditLog)
            .filter(AuditLog.business_id == business_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
            .all()
        )

    def log_import(
        self,
        business_id: str,
        *,
        user_id: str | None,
        record_type: str,
        file_name: str,
        total_rows: int,
        imported_rows: int,
        skipped_rows: int,
        error_rows: int,
        status: str = "completed",
    ) -> ImportLog:
        entry = ImportLog(
            business_id=business_id,
            user_id=user_id,
            record_type=record_type,
            file_name=file_name,
            total_rows=total_rows,
            imported_rows=imported_rows,
            skipped_rows=skipped_rows,
            error_rows=error_rows,
            status=status,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def list_imports(self, business_id: str, limit: int = 50) -> list[ImportLog]:
        return (
            self.db.query(ImportLog)
            .filter(ImportLog.business_id == business_id)
            .order_by(ImportLog.created_at.desc())
            .limit(limit)
            .all()
        )
