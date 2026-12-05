"""FastAPI dependencies: settings, database session and authentication."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import Unauthorized
from research_panel.core.security import TokenError, decode_access_token
from research_panel.services.dispatch_protocol import RunDispatcher

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Return the settings attached to the running application."""
    settings: Settings = request.app.state.settings
    return settings


def get_database(request: Request) -> Database:
    """Return the database handle attached to the running application."""
    database: Database = request.app.state.db
    return database


def get_dispatcher(request: Request) -> RunDispatcher:
    """Return the run dispatcher attached to the running application."""
    dispatcher: RunDispatcher = request.app.state.dispatcher
    return dispatcher


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a session for one request; services commit their own work."""
    database = get_database(request)
    async with database.session() as session:
        yield session


async def get_current_admin(
    settings: Annotated[Settings, Depends(get_app_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> str:
    """Validate the bearer token and return the administrator email."""
    if credentials is None:
        message = "Требуется авторизация"
        raise Unauthorized(message)
    try:
        claims = decode_access_token(credentials.credentials, settings.secret_key.get_secret_value())
    except TokenError as error:
        raise Unauthorized(str(error)) from error
    if claims.subject.casefold() != str(settings.admin_email).casefold():
        message = "Токен выдан другому пользователю"
        raise Unauthorized(message)
    return claims.subject


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
CurrentAdminDep = Annotated[str, Depends(get_current_admin)]
DispatcherDep = Annotated[RunDispatcher, Depends(get_dispatcher)]
