import logging
from unittest.mock import Mock

import httpx
import pytest

from app.core.config import Settings
from app.services import mailer


@pytest.fixture
def mail_settings(monkeypatch):
    settings = Settings(
        _env_file=None,
        environment="production",
        email_api_key="brevo-test-key",
        smtp_from="Bookings <sender@gmail.com>",
    )
    monkeypatch.setattr(mailer, "get_settings", lambda: settings)
    return settings


@pytest.mark.parametrize(
    ("sender", "expected_name"),
    [
        ("Bookings <sender@gmail.com>", "Bookings"),
        ("sender@gmail.com", "ReserveHub"),
    ],
)
def test_email_uses_brevo_https_payload(monkeypatch, mail_settings, sender, expected_name):
    mail_settings.smtp_from = sender
    response = httpx.Response(
        201,
        request=httpx.Request("POST", "https://api.brevo.com/v3/smtp/email"),
        json={"messageId": "test-message"},
    )
    post = Mock(return_value=response)
    monkeypatch.setattr(mailer.httpx, "post", post)

    mailer.send_email("recipient@example.com", "Verify your account", "verification-body")

    post.assert_called_once_with(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": "brevo-test-key", "Accept": "application/json"},
        json={
            "sender": {"name": expected_name, "email": "sender@gmail.com"},
            "to": [{"email": "recipient@example.com"}],
            "subject": "Verify your account",
            "textContent": "verification-body",
        },
        timeout=15,
    )


@pytest.mark.parametrize("environment", ["development", "production"])
def test_missing_key_skips_delivery(monkeypatch, caplog, mail_settings, environment):
    mail_settings.email_api_key = ""
    mail_settings.environment = environment
    post = Mock()
    monkeypatch.setattr(mailer.httpx, "post", post)
    caplog.set_level(logging.WARNING, logger=mailer.__name__)

    mailer.send_email("recipient@example.com", "Verify", "verification-body")

    post.assert_not_called()
    record = caplog.records[-1]
    if environment == "development":
        assert record.getMessage() == "email_dev_console"
        assert record.__dict__["body"] == "verification-body"
    else:
        assert record.getMessage() == "email_not_configured"
        assert "body" not in record.__dict__


@pytest.mark.parametrize("failure", ["http_error", "connection_error"])
def test_delivery_failures_are_logged(monkeypatch, caplog, mail_settings, failure):
    request = httpx.Request("POST", "https://api.brevo.com/v3/smtp/email")
    if failure == "http_error":
        post = Mock(return_value=httpx.Response(401, request=request))
    else:
        post = Mock(side_effect=httpx.ConnectError("Connection failed", request=request))
    monkeypatch.setattr(mailer.httpx, "post", post)

    mailer.send_email("recipient@example.com", "Verify", "verification-body")

    assert "email_send_failed" in caplog.text
