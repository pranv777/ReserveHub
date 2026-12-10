"""Password hashing and access tokens issued/verified by this API (HS256).

Identity comes only from the verified ``sub`` claim. Roles are NEVER read from token claims;
they come from the ``profiles`` table.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.errors import AppError, UnauthorizedError

_hasher = PasswordHasher()
# Verified against when the email is unknown, so timing does not reveal which emails exist.
DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _secret() -> str:
    secret = get_settings().jwt_secret
    if len(secret) < 32:
        raise AppError(
            "Authentication is not configured on the server.",
            code="auth_not_configured",
        )
    return secret


def create_access_token(user_id: UUID, email: str | None) -> tuple[str, int]:
    s = get_settings()
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": str(user_id),
        "aud": s.jwt_audience,
        "iss": s.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_minutes),
    }
    if email:
        claims["email"] = email
    return jwt.encode(claims, _secret(), algorithm="HS256"), s.access_token_minutes * 60


def verify_access_token(token: str) -> dict[str, Any]:
    s = get_settings()
    try:
        return jwt.decode(
            token,
            _secret(),
            algorithms=["HS256"],
            audience=s.jwt_audience,
            issuer=s.jwt_issuer,
            options={"require": ["exp", "sub", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("The access token has expired.", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("The access token is invalid.", code="invalid_token") from exc


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_opaque_token() -> tuple[str, str]:
    """(raw value for the user, hash for the database). 256 bits, so plain SHA-256 is enough."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)
