"""Transactional email delivery through Brevo's HTTPS API."""

import logging
from email.utils import parseaddr

import httpx

from app.core.config import get_settings

logger = logging.getLogger("reservehub.email")


def send_email(to: str, subject: str, body: str) -> None:
    """Never raises: a mail outage must not fail the request. Users can request a new email."""
    s = get_settings()
    if not s.email_api_key:
        if s.environment == "development":
            # Dev convenience only: the body contains the one-time link.
            logger.warning("email_dev_console", extra={"to": to, "subject": subject, "body": body})
        else:
            logger.error("email_not_configured", extra={"subject": subject})
        return
    try:
        sender_name, sender_email = parseaddr(s.smtp_from)
        r = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": s.email_api_key, "Accept": "application/json"},
            json={
                "sender": {"name": sender_name or "ReserveHub", "email": sender_email},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": body,
            },
            timeout=15,
        )
        r.raise_for_status()
    except Exception:
        logger.exception("email_send_failed", extra={"subject": subject})


def _link(path: str, raw_token: str) -> str:
    return f"{get_settings().frontend_url.rstrip('/')}{path}?token={raw_token}"


def send_verification_email(to: str, raw_token: str) -> None:
    hours = get_settings().verify_token_hours
    send_email(
        to,
        "Verify your ReserveHub email",
        "Welcome to ReserveHub.\n\nConfirm your email address to finish creating your account:\n"
        f"{_link('/verify-email', raw_token)}\n\n"
        f"This link expires in {hours} hours. If you didn't sign up, ignore this email.\n",
    )


def send_password_reset_email(to: str, raw_token: str) -> None:
    minutes = get_settings().reset_token_minutes
    send_email(
        to,
        "Reset your ReserveHub password",
        "Someone asked to reset the password for this account. To choose a new one, open:\n"
        f"{_link('/reset-password', raw_token)}\n\n"
        f"This link expires in {minutes} minutes and works once. "
        "If this wasn't you, ignore this email; your password has not changed.\n",
    )
