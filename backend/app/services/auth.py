import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    verify_password,
)
from app.core.time import utcnow
from app.models.auth import AuthToken, RefreshToken
from app.models.profile import Profile
from app.services.audit import record_audit

KIND_VERIFY = "verify_email"
KIND_RESET = "reset_password"
# A just-rotated refresh token replayed within this window is a benign race (two tabs), not theft.
REUSE_GRACE = timedelta(seconds=10)


@dataclass
class SessionTokens:
    access_token: str
    expires_in: int
    refresh_token: str
    refresh_expires_in: int


def _find_by_email(db: Session, email: str) -> Profile | None:
    return db.execute(
        select(Profile).where(func.lower(Profile.email) == email)
    ).scalar_one_or_none()


# ---- one-time email tokens -------------------------------------------------------------------


def _create_token(db: Session, user_id: uuid.UUID, kind: str, ttl: timedelta) -> str:
    raw, hashed = new_opaque_token()
    db.execute(  # only the newest link of each kind stays valid
        update(AuthToken)
        .where(AuthToken.user_id == user_id, AuthToken.kind == kind, AuthToken.used_at.is_(None))
        .values(used_at=utcnow())
    )
    db.add(AuthToken(user_id=user_id, kind=kind, token_hash=hashed, expires_at=utcnow() + ttl))
    return raw


def _consume_token(db: Session, raw: str, kind: str) -> uuid.UUID:
    """FOR UPDATE makes a concurrent double-use serialise: the second caller sees used_at set."""
    tok = db.execute(
        select(AuthToken)
        .where(AuthToken.token_hash == hash_token(raw), AuthToken.kind == kind)
        .with_for_update()
    ).scalar_one_or_none()
    if tok is None or tok.used_at is not None or tok.expires_at <= utcnow():
        raise BadRequestError(
            "This link is invalid or has expired.",
            code="invalid_or_expired_token",
        )
    tok.used_at = utcnow()
    return tok.user_id


# ---- registration / login --------------------------------------------------------------------


def register(
    db: Session, email: str, password: str, display_name: str | None
) -> tuple[Profile, str]:
    """Caller commits, then emails the returned raw token. Role is never taken from input."""
    profile = Profile(
        id=uuid.uuid4(),
        email=email,
        display_name=display_name,
        password_hash=hash_password(password),
    )
    db.add(profile)
    try:
        db.flush()
    except IntegrityError as exc:  # unique index on lower(email)
        raise ConflictError(
            "An account with this email already exists.", code="email_taken"
        ) from exc
    db.refresh(profile)
    record_audit(db, "user.registered", profile.id, "profile", profile.id, {})
    raw = _create_token(
        db,
        profile.id,
        KIND_VERIFY,
        timedelta(hours=get_settings().verify_token_hours),
    )
    return profile, raw


def authenticate(db: Session, email: str, password: str) -> Profile:
    profile = _find_by_email(db, email)
    stored = profile.password_hash if profile and profile.password_hash else DUMMY_HASH
    ok = verify_password(password, stored)  # always runs, so timing is similar either way
    if profile is None or not profile.password_hash or not ok:
        raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")
    if not profile.is_active:
        raise ForbiddenError("This account is disabled.", code="account_disabled")
    if profile.email_verified_at is None:
        raise ForbiddenError(
            "Please verify your email address before signing in.", code="email_not_verified"
        )
    return profile


# ---- sessions (access + rotating refresh tokens) ---------------------------------------------


def issue_session(
    db: Session, profile: Profile, family_id: uuid.UUID | None = None
) -> SessionTokens:
    s = get_settings()
    raw, hashed = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=profile.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hashed,
            expires_at=utcnow() + timedelta(days=s.refresh_token_days),
        )
    )
    access, expires_in = create_access_token(profile.id, profile.email)
    return SessionTokens(access, expires_in, raw, s.refresh_token_days * 86400)


def refresh(db: Session, raw: str) -> tuple[Profile, SessionTokens]:
    now = utcnow()
    invalid = UnauthorizedError(
        "The refresh token is invalid or expired.", code="invalid_refresh_token"
    )
    tok = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update()
    ).scalar_one_or_none()
    if tok is None or tok.expires_at <= now:
        raise invalid
    if tok.revoked_at is not None:
        if tok.revoked_at <= now - REUSE_GRACE:
            # A rotated token came back: assume it was stolen and end the whole login family.
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == tok.family_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            db.commit()  # the one deliberate commit in a service: it must survive the 401 below
        raise invalid
    profile = db.get(Profile, tok.user_id)
    if profile is None or not profile.is_active:
        raise invalid
    tok.revoked_at = now
    return profile, issue_session(db, profile, tok.family_id)


def logout(db: Session, raw: str) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


# ---- email verification ----------------------------------------------------------------------


def verify_email(db: Session, raw: str) -> Profile:
    profile = db.get(Profile, _consume_token(db, raw, KIND_VERIFY))
    if profile is None or not profile.is_active:
        raise ForbiddenError("This account is disabled.", code="account_disabled")
    if profile.email_verified_at is None:
        profile.email_verified_at = utcnow()
        record_audit(db, "user.email_verified", profile.id, "profile", profile.id, {})
    return profile


def resend_verification(db: Session, email: str) -> tuple[str, str] | None:
    """Returns (address, raw token) to email, or None. The caller always answers 202."""
    profile = _find_by_email(db, email)
    if profile is None or not profile.is_active or profile.email_verified_at is not None:
        return None
    raw = _create_token(
        db,
        profile.id,
        KIND_VERIFY,
        timedelta(hours=get_settings().verify_token_hours),
    )
    return str(profile.email), raw


# ---- password reset --------------------------------------------------------------------------


def forgot_password(db: Session, email: str) -> tuple[str, str] | None:
    profile = _find_by_email(db, email)
    if profile is None or not profile.is_active or not profile.password_hash:
        return None
    raw = _create_token(
        db, profile.id, KIND_RESET, timedelta(minutes=get_settings().reset_token_minutes)
    )
    record_audit(db, "user.password_reset_requested", profile.id, "profile", profile.id, {})
    return str(profile.email), raw


def reset_password(db: Session, raw: str, new_password: str) -> None:
    user_id = _consume_token(db, raw, KIND_RESET)
    profile = db.get(Profile, user_id)
    if profile is None or not profile.is_active:
        raise BadRequestError(
            "This link is invalid or has expired.",
            code="invalid_or_expired_token",
        )
    profile.password_hash = hash_password(new_password)
    if profile.email_verified_at is None:  # receiving the reset email proves mailbox ownership
        profile.email_verified_at = utcnow()
    revoke_all_sessions(db, user_id)
    record_audit(db, "user.password_reset", user_id, "profile", user_id, {})
