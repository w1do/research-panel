"""Secret encryption, masking and access-token signing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from cryptography.fernet import Fernet, InvalidToken

ACCESS_TOKEN_TTL = timedelta(days=7)
_MASK_ELLIPSIS = "…"
_MIN_MASKABLE_LENGTH = 8


class TokenError(Exception):
    """Access token cannot be verified."""


def _derive_fernet_key(secret_key: str) -> bytes:
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class SecretCipher:
    """Symmetric encryption of external service API keys."""

    def __init__(self, secret_key: str) -> None:
        self._fernet = Fernet(_derive_fernet_key(secret_key))

    def encrypt(self, value: str) -> str:
        """Encrypt a plaintext secret into an opaque token."""
        return self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        """Decrypt a token produced by :meth:`encrypt`."""
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError) as error:
            message = "Не удалось расшифровать секрет: неверный ключ шифрования"
            raise ValueError(message) from error


def mask_secret(value: str | None) -> str | None:
    """Return a preview of a secret: ``sk-…abcd`` keeps the last four chars."""
    if value is None:
        return None
    if len(value) < _MIN_MASKABLE_LENGTH:
        return _MASK_ELLIPSIS
    return f"{value[:3]}{_MASK_ELLIPSIS}{value[-4:]}"


def mask_proxy_url(value: str | None) -> str | None:
    """Mask the password inside a proxy URL."""
    if value is None:
        return None
    parts = urlsplit(value)
    if parts.password is None:
        return value
    host_port = parts.netloc.rsplit("@", 1)[-1]
    userinfo = f"{parts.username}:***" if parts.username else ":***"
    return urlunsplit(parts._replace(netloc=f"{userinfo}@{host_port}"))


def verify_password(candidate: str, expected: str) -> bool:
    """Compare passwords in constant time."""
    return hmac.compare_digest(
        hashlib.sha256(candidate.encode("utf-8")).digest(),
        hashlib.sha256(expected.encode("utf-8")).digest(),
    )


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """Decoded access-token payload."""

    subject: str
    issued_at: datetime
    expires_at: datetime


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _sign(signing_input: str, secret_key: str) -> str:
    signature = hmac.new(secret_key.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return _b64encode(signature)


def create_access_token(
    subject: str,
    secret_key: str,
    *,
    ttl: timedelta = ACCESS_TOKEN_TTL,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    """Build an HS256-signed JWT and return it with its expiry moment."""
    issued_at = (now or datetime.now(tz=UTC)).astimezone(UTC)
    expires_at = issued_at + ttl
    header = _b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("ascii"))
    payload = _b64encode(
        json.dumps(
            {
                "sub": subject,
                "iat": int(issued_at.timestamp()),
                "exp": int(expires_at.timestamp()),
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}"
    return f"{signing_input}.{_sign(signing_input, secret_key)}", expires_at


def decode_access_token(token: str, secret_key: str, *, now: datetime | None = None) -> TokenClaims:
    """Verify an access token and return its claims."""
    parts = token.split(".")
    if len(parts) != 3:
        message = "Неверный формат токена"
        raise TokenError(message)
    header, payload, signature = parts
    expected_signature = _sign(f"{header}.{payload}", secret_key)
    if not hmac.compare_digest(signature, expected_signature):
        message = "Подпись токена не совпадает"
        raise TokenError(message)
    try:
        header_data: dict[str, Any] = json.loads(_b64decode(header))
        payload_data: dict[str, Any] = json.loads(_b64decode(payload))
    except (ValueError, TypeError) as error:
        message = "Неверный формат токена"
        raise TokenError(message) from error
    if header_data.get("alg") != "HS256":
        message = "Неподдерживаемый алгоритм подписи"
        raise TokenError(message)
    subject = payload_data.get("sub")
    issued_at = payload_data.get("iat")
    expires_at = payload_data.get("exp")
    if not isinstance(subject, str) or not isinstance(issued_at, int) or not isinstance(expires_at, int):
        message = "Токен не содержит обязательных полей"
        raise TokenError(message)
    expiry = datetime.fromtimestamp(expires_at, tz=UTC)
    if expiry <= (now or datetime.now(tz=UTC)).astimezone(UTC):
        message = "Срок действия токена истёк"
        raise TokenError(message)
    return TokenClaims(
        subject=subject,
        issued_at=datetime.fromtimestamp(issued_at, tz=UTC),
        expires_at=expiry,
    )
