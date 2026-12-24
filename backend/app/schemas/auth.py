from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.guardrails import normalize_allergens, normalize_diet


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)
    city: str = Field(default="Bengaluru", min_length=1, max_length=64)
    address: str = Field(..., min_length=1, max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    default_budget: int | None = Field(default=None, ge=0)

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned:
            raise ValueError("Invalid email address.")
        return cleaned

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _normalize_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, v: str) -> str:
        return v.strip().lower()


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, min_length=1, max_length=500)
    city: str | None = Field(default=None, min_length=1, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: str | None = Field(default=None)
    allergens: list[str] | None = Field(default=None)
    default_budget: int | None = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _normalize_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return normalize_allergens(v)


class EvalTokenRequest(BaseModel):
    diet: str | None = Field(default=None)
    allergens: list[str] | None = Field(default=None)
    city: str | None = Field(default=None, max_length=64)
    budget: int | None = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _normalize_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return normalize_allergens(v)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: str
    allergens: list[str]
    default_budget: int | None = None
    is_eval_user: bool = False
    created_at: datetime
    updated_at: datetime


class AuthResponse(BaseModel):
    token: str
    user: UserResponse


class TokenResponse(BaseModel):
    token: str
