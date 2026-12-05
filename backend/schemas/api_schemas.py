"""
Pydantic request/response schemas for the API.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator


# ─── Auth Schemas ────────────────────────────────────────────────────────────

class SignUpRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("confirm_password")
    @classmethod
    def passwords_match(cls, v: str, info) -> str:
        if "password" in info.data and v != info.data["password"]:
            raise ValueError("Passwords do not match")
        return v

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: str
    created_at: datetime | None = None


# Forward reference fix
AuthResponse.model_rebuild()


# ─── Project Schemas ─────────────────────────────────────────────────────────

class ProjectCreateRequest(BaseModel):
    project_name: str = Field(..., min_length=1, max_length=200)
    source_type: str = Field(..., pattern="^(git_url|zip_upload)$")
    git_url: str | None = None
    branch: str = "main"

    @field_validator("git_url")
    @classmethod
    def validate_git_url(cls, v: str | None, info) -> str | None:
        if info.data.get("source_type") == "git_url" and not v:
            raise ValueError("Git URL is required for git_url source type")
        if v:
            if not (
                v.startswith("https://") or
                v.startswith("http://") or
                v.startswith("git@")
            ):
                raise ValueError("Invalid Git URL format")
        return v


class ProjectResponse(BaseModel):
    id: str
    project_name: str
    source_type: str
    git_url: str | None = None
    branch: str | None = None
    created_at: datetime | None = None


# ─── Analysis Schemas ────────────────────────────────────────────────────────

class AnalysisStartRequest(BaseModel):
    project_id: str
    analysis_mode: str = Field("full", pattern="^(full|compare)$")
    base_commit: str | None = None
    head_commit: str | None = None

    @field_validator("base_commit")
    @classmethod
    def validate_base_commit(cls, v: str | None, info) -> str | None:
        if info.data.get("analysis_mode") == "compare" and not v:
            raise ValueError("Base commit required for compare mode")
        return v

    @field_validator("head_commit")
    @classmethod
    def validate_head_commit(cls, v: str | None, info) -> str | None:
        if info.data.get("analysis_mode") == "compare" and not v:
            raise ValueError("Head commit required for compare mode")
        return v


class AnalysisStatusResponse(BaseModel):
    id: str
    status: str
    project_name: str
    analysis_mode: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None
    module_statuses: dict[str, Any] = {}
    summary: dict[str, Any] | None = None


class AnalysisReportResponse(BaseModel):
    id: str
    status: str
    project_name: str
    analysis_mode: str
    source_type: str
    git_url: str | None = None
    branch: str | None = None
    base_commit: str | None = None
    head_commit: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None
    module_statuses: dict[str, Any] = {}
    static_analysis: dict[str, Any] | None = None
    defect_prediction: dict[str, Any] | None = None
    cicd_prediction: dict[str, Any] | None = None
    explainability: dict[str, Any] | None = None
    summary: dict[str, Any] | None = None
    errors: list[str] = []


class AnalysisHistoryResponse(BaseModel):
    total: int
    page: int
    page_size: int
    runs: list[AnalysisStatusResponse]


# ─── Error Schema ────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    detail: str
    status_code: int = 400
