"""Secure attachment storage and retrieval service (PRD Section 8.5 INV-07 & 12.12).

Supports pluggable storage backends:
- Cloudflare R2 (S3-compatible API via boto3) for persistent cloud storage.
- Local filesystem fallback for development and unit tests.
"""

from __future__ import annotations

import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from src.config.settings import PROJECT_ROOT, get_settings
from src.database.models import Attachment, Invoice, Payable
from src.database.repositories import AuditLogRepository, assert_workspace_access
from src.utils.observability import log_event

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


def _validate_storage_key(storage_key: str) -> str:
    """Reject traversal sequences and absolute paths across all backends."""
    norm = (storage_key or "").replace("\\", "/").lstrip("/")
    parts = [p for p in norm.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise PermissionError("Invalid attachment storage path.")
    return "/".join(parts)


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


class StorageBackend(ABC):
    """Abstract binary storage backend for workspace attachments."""

    backend_name: str

    @abstractmethod
    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, storage_key: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        raise NotImplementedError


class LocalStorageBackend(StorageBackend):
    """Stores attachment files on the local filesystem (dev & test default)."""

    backend_name = "local"

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or UPLOAD_ROOT).resolve()

    def _resolve_safe_path(self, storage_key: str) -> Path:
        safe_key = _validate_storage_key(storage_key)
        target = (self.root / safe_key).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise PermissionError("Invalid attachment storage path.") from exc
        return target

    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str) -> None:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def get_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.exists():
            raise FileNotFoundError("Stored document file is missing on disk.")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if target.exists():
            target.unlink()


class R2StorageBackend(StorageBackend):
    """Stores attachments in Cloudflare R2 (or any S3-compatible bucket)."""

    backend_name = "r2"

    def __init__(
        self,
        *,
        bucket_name: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        s3_client: Any = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.endpoint_url = endpoint_url
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        self._client = s3_client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import boto3  # type: ignore[import-not-found]
            from botocore.config import Config  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required for Cloudflare R2 storage. Run `pip install boto3`."
            ) from exc

        self._client = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
            region_name="auto",
            config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
        )
        return self._client

    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str) -> None:
        key = _validate_storage_key(storage_key)
        self._get_client().put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def get_bytes(self, storage_key: str) -> bytes:
        key = _validate_storage_key(storage_key)
        try:
            resp = self._get_client().get_object(Bucket=self.bucket_name, Key=key)
        except Exception as exc:
            err_code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if err_code in {"NoSuchKey", "404", "NotFound"}:
                raise FileNotFoundError("Stored document file is missing in Cloudflare R2.") from exc
            raise
        body = resp["Body"]
        return body.read() if hasattr(body, "read") else bytes(body)

    def delete(self, storage_key: str) -> None:
        key = _validate_storage_key(storage_key)
        self._get_client().delete_object(Bucket=self.bucket_name, Key=key)


def get_default_storage_backend() -> StorageBackend:
    """Resolve the active storage backend from application settings."""
    settings = get_settings()
    if settings.effective_storage_backend == "r2":
        if not settings.is_r2_configured or not settings.effective_r2_endpoint_url:
            raise RuntimeError(
                "STORAGE_BACKEND is set to 'r2', but R2_ACCOUNT_ID / R2_ACCESS_KEY_ID / "
                "R2_SECRET_ACCESS_KEY / R2_BUCKET_NAME are incomplete."
            )
        return R2StorageBackend(
            bucket_name=settings.r2_bucket_name or "",
            endpoint_url=settings.effective_r2_endpoint_url,
            access_key_id=settings.r2_access_key_id or "",
            secret_access_key=settings.r2_secret_access_key or "",
        )
    return LocalStorageBackend()


class AttachmentService:
    """Manages workspace-isolated invoice and payable document attachments."""

    def __init__(
        self,
        db: Session,
        storage_root: Path | None = None,
        *,
        storage_backend: StorageBackend | None = None,
    ) -> None:
        self.db = db
        self.audit = AuditLogRepository(db)
        if storage_backend is not None:
            self.backend = storage_backend
        elif storage_root is not None:
            self.backend = LocalStorageBackend(storage_root)
        else:
            self.backend = get_default_storage_backend()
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
        """Backward-compatible safe local path resolver."""
        return LocalStorageBackend(self.storage_root)._resolve_safe_path(storage_key)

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
        mime_type = ALLOWED_EXTENSIONS[ext]

        self.backend.put_bytes(storage_key, file_bytes, content_type=mime_type)

        att = Attachment(
            business_id=business_id,
            entity_type=entity_type,
            entity_id=entity_id,
            storage_key=storage_key,
            file_name=safe_name,
            mime_type=mime_type,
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
            after={
                "attachment_id": att.id,
                "file_name": safe_name,
                "mime_type": att.mime_type,
                "size": att.file_size,
                "storage_backend": self.backend.backend_name,
            },
        )
        log_event(
            "attachment_uploaded",
            business_id=business_id,
            entity_type=entity_type,
            size=att.file_size,
            backend=self.backend.backend_name,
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
        return att, self.backend.get_bytes(att.storage_key)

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
        storage_key = att.storage_key
        entity_type, entity_id, fname = att.entity_type, att.entity_id, att.file_name
        self.db.delete(att)
        self.db.flush()
        self.backend.delete(storage_key)

        self.audit.log(
            business_id,
            user_id=user_id,
            action="delete_attachment",
            entity_type=entity_type,
            entity_id=entity_id,
            before={
                "attachment_id": attachment_id,
                "file_name": fname,
                "storage_backend": self.backend.backend_name,
            },
        )
