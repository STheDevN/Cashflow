"""Secure attachment storage and retrieval service (PRD Section 8.5 INV-07 & 12.12)."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from src.config.settings import PROJECT_ROOT, get_settings
from src.database.models import Attachment, Invoice, Payable
from src.database.repositories import AuditLogRepository, assert_workspace_access

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

UPLOAD_ROOT = PROJECT_ROOT / "uploads"


def _sanitize_filename(name: str) -> str:
    base = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned[:180] or "document"


def _check_magic_bytes(ext: str, data: bytes) -> bool:
    """Validate basic file signatures so spoofed extensions are rejected."""
    if ext == ".pdf":
        return data[:5] == b"%PDF-"
    if ext == ".png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"
    if ext in {".jpg", ".jpeg"}:
        return data[:3] == b"\xff\xd8\xff"
    if ext == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


class AttachmentService:
    """Manages workspace-isolated invoice and payable document attachments."""

    def __init__(self, db: Session, storage_root: Path | None = None) -> None:
        self.db = db
        self.audit = AuditLogRepository(db)
        self.storage_root = (storage_root or UPLOAD_ROOT).resolve()

    def _assert_entity_in_workspace(self, business_id: str, entity_type: str, entity_id: str) -> None:
        if entity_type == "invoice":
            exists = (
                self.db.query(Invoice.id)
                .filter(Invoice.business_id == business_id, Invoice.id == entity_id)
                .first()
            )
        elif entity_type == "payable":
            exists = (
                self.db.query(Payable.id)
                .filter(Payable.business_id == business_id, Payable.id == entity_id)
                .first()
            )
        else:
            raise ValueError("Unsupported attachment entity type.")
        if exists is None:
            raise ValueError(f"{entity_type.title()} not found in this workspace.")

    def _resolve_safe_path(self, storage_key: str) -> Path:
        target = (self.storage_root / storage_key).resolve()
        try:
            target.relative_to(self.storage_root)
        except ValueError as exc:
            raise PermissionError("Invalid attachment storage path.") from exc
        return target

    def save_attachment(
        self,
        user_id: str,
        business_id: str,
        *,
        entity_type: str,
        entity_id: str,
        file_name: str,
        file_bytes: bytes,
    ) -> Attachment:
        assert_workspace_access(self.db, user_id, business_id)
        self._assert_entity_in_workspace(business_id, entity_type, entity_id)

        if not file_bytes:
            raise ValueError("Uploaded file is empty.")

        max_mb = get_settings().max_upload_size_mb
        if len(file_bytes) > max_mb * 1024 * 1024:
            raise ValueError(f"File exceeds the maximum allowed size of {max_mb} MB.")

        ext = Path(file_name or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError("Unsupported file type. Allowed formats: PDF, PNG, JPG, JPEG, WEBP.")

        if not _check_magic_bytes(ext, file_bytes):
            raise ValueError(f"File content does not match a valid {ext.upper().lstrip('.')} document.")

        safe_name = _sanitize_filename(file_name)
        stored_file = f"{uuid.uuid4().hex}{ext}"
        storage_key = f"{business_id}/{entity_type}/{stored_file}"
        target_path = self._resolve_safe_path(storage_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(file_bytes)

        att = Attachment(
            business_id=business_id,
            entity_type=entity_type,
            entity_id=entity_id,
            storage_key=storage_key,
            file_name=safe_name,
            mime_type=ALLOWED_EXTENSIONS[ext],
            file_size=len(file_bytes),
            uploaded_by=user_id,
        )
        self.db.add(att)
        self.db.flush()

        self.audit.log(
            business_id,
            user_id=user_id,
            action="upload_attachment",
            entity_type=entity_type,
            entity_id=entity_id,
            after={"attachment_id": att.id, "file_name": safe_name, "mime_type": att.mime_type, "size": att.file_size},
        )
        return att

    def list_attachments(
        self,
        user_id: str,
        business_id: str,
        *,
        entity_type: str,
        entity_id: str,
    ) -> list[Attachment]:
        assert_workspace_access(self.db, user_id, business_id)
        return (
            self.db.query(Attachment)
            .filter(
                Attachment.business_id == business_id,
                Attachment.entity_type == entity_type,
                Attachment.entity_id == entity_id,
            )
            .order_by(Attachment.created_at.desc())
            .all()
        )

    def get_attachment_bytes(
        self,
        user_id: str,
        business_id: str,
        attachment_id: str,
    ) -> tuple[Attachment, bytes]:
        assert_workspace_access(self.db, user_id, business_id)
        att = (
            self.db.query(Attachment)
            .filter(Attachment.business_id == business_id, Attachment.id == attachment_id)
            .first()
        )
        if att is None:
            raise ValueError("Attachment not found in this workspace.")
        path = self._resolve_safe_path(att.storage_key)
        if not path.exists():
            raise FileNotFoundError("Stored document file is missing on disk.")
        return att, path.read_bytes()

    def delete_attachment(
        self,
        user_id: str,
        business_id: str,
        attachment_id: str,
    ) -> None:
        assert_workspace_access(self.db, user_id, business_id)
        att = (
            self.db.query(Attachment)
            .filter(Attachment.business_id == business_id, Attachment.id == attachment_id)
            .first()
        )
        if att is None:
            raise ValueError("Attachment not found in this workspace.")
        path = self._resolve_safe_path(att.storage_key)
        entity_type, entity_id, fname = att.entity_type, att.entity_id, att.file_name
        self.db.delete(att)
        self.db.flush()
        if path.exists():
            path.unlink()

        self.audit.log(
            business_id,
            user_id=user_id,
            action="delete_attachment",
            entity_type=entity_type,
            entity_id=entity_id,
            before={"attachment_id": attachment_id, "file_name": fname},
        )
