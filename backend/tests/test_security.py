"""Secret encryption, masking and token signing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from research_panel.core.security import (
    SecretCipher,
    TokenError,
    create_access_token,
    decode_access_token,
    mask_proxy_url,
    mask_secret,
    verify_password,
)


def test_cipher_roundtrip_keeps_plaintext() -> None:
    cipher = SecretCipher("first-secret-key-for-fernet-derivation")
    encrypted = cipher.encrypt("sk-live-1234567890")

    assert encrypted != "sk-live-1234567890"
    assert cipher.decrypt(encrypted) == "sk-live-1234567890"


def test_cipher_uses_random_iv_for_same_plaintext() -> None:
    cipher = SecretCipher("first-secret-key-for-fernet-derivation")

    assert cipher.encrypt("secret-value") != cipher.encrypt("secret-value")


def test_cipher_rejects_foreign_key() -> None:
    encrypted = SecretCipher("first-secret-key-for-fernet-derivation").encrypt("secret-value")
    foreign = SecretCipher("another-secret-key-for-fernet-derivation")

    with pytest.raises(ValueError, match="расшифровать"):
        foreign.decrypt(encrypted)


def test_mask_secret_shows_last_four_characters() -> None:
    assert mask_secret("sk-live-1234abcd") == "sk-…abcd"


def test_mask_secret_hides_short_values() -> None:
    assert mask_secret("short") == "…"


def test_mask_secret_keeps_none() -> None:
    assert mask_secret(None) is None


def test_verify_password_compares_values() -> None:
    assert verify_password("admin-password", "admin-password") is True
    assert verify_password("admin-password", "other-password") is False


def test_access_token_roundtrip() -> None:
    token, expires_at = create_access_token("admin@example.com", "token-secret-key-0123456789")

    claims = decode_access_token(token, "token-secret-key-0123456789")

    assert claims.subject == "admin@example.com"
    assert claims.expires_at == expires_at.replace(microsecond=0)
    assert timedelta(days=6) < expires_at - datetime.now(tz=UTC) <= timedelta(days=7)


def test_expired_token_is_rejected() -> None:
    issued_at = datetime(2024, 1, 1, tzinfo=UTC)
    token, _ = create_access_token(
        "admin@example.com",
        "token-secret-key-0123456789",
        ttl=timedelta(minutes=1),
        now=issued_at,
    )

    with pytest.raises(TokenError, match="истёк"):
        decode_access_token(token, "token-secret-key-0123456789", now=issued_at + timedelta(minutes=5))


def test_tampered_token_is_rejected() -> None:
    token, _ = create_access_token("admin@example.com", "token-secret-key-0123456789")
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-2]}xx"

    with pytest.raises(TokenError, match="Подпись"):
        decode_access_token(tampered, "token-secret-key-0123456789")


def test_token_signed_with_other_secret_is_rejected() -> None:
    token, _ = create_access_token("admin@example.com", "token-secret-key-0123456789")

    with pytest.raises(TokenError, match="Подпись"):
        decode_access_token(token, "other-token-secret-key-9876543210")


def test_malformed_token_is_rejected() -> None:
    with pytest.raises(TokenError, match="формат"):
        decode_access_token("not-a-token", "token-secret-key-0123456789")


def test_mask_proxy_url_masks_password() -> None:
    assert mask_proxy_url("socks5://user:secret@proxy:1080") == "socks5://user:***@proxy:1080"
    assert mask_proxy_url("http://proxy:8080") == "http://proxy:8080"
    assert mask_proxy_url(None) is None
