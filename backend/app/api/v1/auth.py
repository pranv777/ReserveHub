from dataclasses import asdict
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Request, Response

from app.api.deps import DB
from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.models.profile import Profile
from app.schemas.auth import (
    AuthOut,
    EmailIn,
    LoginIn,
    MessageOut,
    RefreshIn,
    RegisterIn,
    ResetIn,
    TokenIn,
)
from app.schemas.bookings import MeOut
from app.services import auth as svc
from app.services import mailer, rate_limit

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
    responses={
        401: {"description": "Invalid credentials or token"},
        409: {"description": "Email taken"},
        429: {"description": "Rate limited (see Retry-After)"},
    },
)

HOUR = timedelta(hours=1)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _issue(profile: Profile, tokens: svc.SessionTokens) -> AuthOut:
    return AuthOut(
        **asdict(tokens),
        user=MeOut(
            id=profile.id,
            email=profile.email,
            display_name=profile.display_name,
            role=profile.role,
        ),
    )


def _throttle(key: str, limit: int, window: timedelta) -> None:
    rate_limit.check(key, limit, window)
    rate_limit.hit(key)


def _throttle_mail(request: Request, email: str, action: str) -> None:
    _throttle(f"{action}:email:{email}", 3, HOUR)  # keyed by the submitted text: no enumeration
    _throttle(f"{action}:ip:{_ip(request)}", 10, HOUR)


@router.post(
    "/register",
    response_model=MessageOut,
    status_code=201,
    summary="Create a member account",
)
def register(payload: RegisterIn, request: Request, background: BackgroundTasks, db: DB):
    _throttle(f"register:ip:{_ip(request)}", 10, HOUR)
    profile, raw = svc.register(db, payload.email, payload.password, payload.display_name)
    db.commit()
    background.add_task(mailer.send_verification_email, str(profile.email), raw)
    return MessageOut(message="Account created. Check your email for a verification link.")


@router.post("/login", response_model=AuthOut, summary="Sign in with email and password")
def login(payload: LoginIn, request: Request, db: DB):
    s = get_settings()
    window = timedelta(minutes=s.login_window_minutes)
    email_key, ip_key = f"login:email:{payload.email}", f"login:ip:{_ip(request)}"
    rate_limit.check(email_key, s.login_max_failures, window)
    rate_limit.check(ip_key, s.login_max_failures * 4, window)
    try:
        profile = svc.authenticate(db, payload.email, payload.password)
    except UnauthorizedError as exc:
        if exc.code == "invalid_credentials":
            rate_limit.hit(email_key)
            rate_limit.hit(ip_key)
        raise
    rate_limit.reset(email_key)
    tokens = svc.issue_session(db, profile)
    db.commit()
    return _issue(profile, tokens)


@router.post("/refresh", response_model=AuthOut, summary="Rotate a refresh token for a new session")
def refresh(payload: RefreshIn, db: DB):
    profile, tokens = svc.refresh(db, payload.refresh_token)
    db.commit()
    return _issue(profile, tokens)


@router.post("/logout", status_code=204, summary="Revoke a refresh token")
def logout(payload: RefreshIn, db: DB) -> Response:
    svc.logout(db, payload.refresh_token)
    db.commit()
    return Response(status_code=204)


@router.post(
    "/verify-email",
    response_model=AuthOut,
    summary="Confirm an email address and sign in",
)
def verify_email(payload: TokenIn, db: DB):
    profile = svc.verify_email(db, payload.token)
    tokens = svc.issue_session(db, profile)
    db.commit()
    return _issue(profile, tokens)


@router.post(
    "/resend-verification",
    response_model=MessageOut,
    status_code=202,
    summary="Email a new verification link (always 202)",
)
def resend_verification(payload: EmailIn, request: Request, background: BackgroundTasks, db: DB):
    _throttle_mail(request, payload.email, "resend")
    result = svc.resend_verification(db, payload.email)
    db.commit()
    if result:
        background.add_task(mailer.send_verification_email, *result)
    return MessageOut(message="If that account needs verification, an email is on its way.")


@router.post(
    "/forgot-password",
    response_model=MessageOut,
    status_code=202,
    summary="Email a password reset link (always 202)",
)
def forgot_password(payload: EmailIn, request: Request, background: BackgroundTasks, db: DB):
    _throttle_mail(request, payload.email, "forgot")
    result = svc.forgot_password(db, payload.email)
    db.commit()
    if result:
        background.add_task(mailer.send_password_reset_email, *result)
    return MessageOut(message="If an account exists for that email, a reset link is on its way.")


@router.post(
    "/reset-password",
    response_model=MessageOut,
    summary="Set a new password from a reset link",
)
def reset_password(payload: ResetIn, db: DB):
    svc.reset_password(db, payload.token, payload.password)
    db.commit()
    return MessageOut(message="Your password has been changed. Please sign in.")
