"""Authentication schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from src.utils.validators import normalize_email


class UserRegister(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Name is required.")
        return cleaned

    @field_validator("password")
    @classmethod
    def _strip_password(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        return cleaned


class UserLogin(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("password")
    @classmethod
    def _strip_password(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Password is required.")
        return cleaned


class PasswordResetConfirm(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    reset_code: str = Field(..., min_length=4, max_length=32)
    new_password: str = Field(..., min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("reset_code")
    @classmethod
    def _strip_code(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Reset code is required.")
        return cleaned

    @field_validator("new_password")
    @classmethod
    def _strip_password(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 8:
            raise ValueError("New password must be at least 8 characters long.")
        return cleaned
