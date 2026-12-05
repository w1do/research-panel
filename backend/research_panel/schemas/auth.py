"""Authentication contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Учётные данные администратора для входа."""

    email: EmailStr = Field(
        description="Email администратора инсталляции.",
        examples=["admin@example.com"],
    )
    password: str = Field(
        min_length=1,
        max_length=256,
        description="Пароль администратора; в ответах никогда не возвращается.",
        examples=["admin-password"],
    )


class TokenResponse(BaseModel):
    """Выданный токен доступа."""

    access_token: str = Field(
        description="JWT для заголовка `Authorization: Bearer <token>`; действует 7 дней.",
        examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature"],
    )
    token_type: Literal["bearer"] = Field(
        default="bearer",
        description="Схема авторизации; всегда `bearer`.",
        examples=["bearer"],
    )
    expires_at: datetime = Field(
        description="Момент истечения токена в UTC.",
        examples=["2026-12-10T08:00:00Z"],
    )


class AdminRead(BaseModel):
    """Текущий авторизованный администратор."""

    email: EmailStr = Field(
        description="Email администратора, которому принадлежит предъявленный токен.",
        examples=["admin@example.com"],
    )
