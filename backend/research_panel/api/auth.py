"""Administrator authentication."""

from __future__ import annotations

from fastapi import APIRouter

from research_panel.api.deps import CurrentAdminDep, SettingsDep
from research_panel.api.errors import UNAUTHORIZED_RESPONSE, VALIDATION_RESPONSE
from research_panel.core.exceptions import Unauthorized
from research_panel.core.security import create_access_token, verify_password
from research_panel.schemas.auth import AdminRead, LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Вход администратора",
    response_description="Токен выдан, срок действия — в поле expires_at.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def login(payload: LoginRequest, settings: SettingsDep) -> TokenResponse:
    """Меняет email и пароль администратора на токен доступа.

    Токен действует 7 дней и передаётся дальше в заголовке `Authorization: Bearer`. Неверная пара
    email/пароль даёт `401` с кодом `unauthorized`. Авторизация для вызова не требуется,
    побочных эффектов нет.
    """
    email_matches = payload.email.casefold() == str(settings.admin_email).casefold()
    password_matches = verify_password(payload.password, settings.admin_password.get_secret_value())
    if not (email_matches and password_matches):
        message = "Неверный email или пароль"
        raise Unauthorized(message)
    token, expires_at = create_access_token(
        str(settings.admin_email),
        settings.secret_key.get_secret_value(),
    )
    return TokenResponse(access_token=token, expires_at=expires_at)


@router.get(
    "/me",
    response_model=AdminRead,
    summary="Текущий администратор",
    response_description="Администратор, которому принадлежит предъявленный токен.",
    responses={401: UNAUTHORIZED_RESPONSE},
)
async def me(admin_email: CurrentAdminDep) -> AdminRead:
    """Возвращает администратора, которому принадлежит предъявленный токен.

    Требует авторизации: без заголовка `Authorization` или с просроченным токеном вернётся `401`
    с кодом `unauthorized`. Побочных эффектов нет.
    """
    return AdminRead(email=admin_email)
