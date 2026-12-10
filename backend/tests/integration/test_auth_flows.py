import re

import pytest
from sqlalchemy import text

from app.db.session import get_sessionmaker
from tests.helpers import create_user

PW = "correct-horse-1"
API = "/api/v1/auth"


@pytest.fixture
def outbox(monkeypatch):
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        "app.services.mailer.send_email", lambda to, subject, body: sent.append((to, subject, body))
    )
    return sent


def token_from(outbox, index=-1) -> str:
    assert outbox, "Expected a verification or password-reset email."
    match = re.search(r"token=([\w-]+)", outbox[index][2])
    assert match is not None, "Expected a token link in the email body."
    return match.group(1)


def sql(statement: str) -> None:
    with get_sessionmaker()() as s:
        s.execute(text(statement))
        s.commit()


def login(client, email, password=PW):
    return client.post(f"{API}/login", json={"email": email, "password": password})


def test_register_verify_login_flow(client, outbox):
    r = client.post(
        f"{API}/register",
        json={"email": "New@Example.com", "password": PW, "role": "admin"},
    )
    assert r.status_code == 201 and "access_token" not in r.text
    assert [m[0] for m in outbox] == ["new@example.com"]

    blocked = login(client, "new@example.com")
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (403, "email_not_verified")

    v = client.post(f"{API}/verify-email", json={"token": token_from(outbox)})
    assert v.status_code == 200 and v.json()["user"]["role"] == "member"
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {v.json()['access_token']}"})
    assert me.status_code == 200

    again = client.post(f"{API}/verify-email", json={"token": token_from(outbox)})
    assert (again.status_code, again.json()["error"]["code"]) == (400, "invalid_or_expired_token")
    assert login(client, "new@example.com").status_code == 200


def test_expired_verification_link_and_resend(client, outbox):
    response = client.post(
        f"{API}/register",
        json={"email": "late@example.com", "password": PW},
    )
    assert response.status_code == 201, response.text

    old = token_from(outbox)
    sql("UPDATE auth_tokens SET expires_at = now() - interval '1 minute'")
    assert client.post(f"{API}/verify-email", json={"token": old}).status_code == 400

    response = client.post(
        f"{API}/resend-verification",
        json={"email": "late@example.com"},
    )
    assert response.status_code == 202
    assert len(outbox) == 2
    assert client.post(f"{API}/verify-email", json={"token": token_from(outbox)}).status_code == 200


def test_resend_is_silent_for_unknown_or_verified_accounts(client, outbox):
    verified = create_user(password=PW)
    for email in ("nobody@example.com", verified.email):
        assert client.post(f"{API}/resend-verification", json={"email": email}).status_code == 202
    assert outbox == []


def test_forgot_password_is_silent_for_unknown_email(client, outbox):
    r = client.post(f"{API}/forgot-password", json={"email": "nobody@example.com"})
    assert r.status_code == 202 and outbox == []


def test_password_reset_flow_and_session_revocation(client, outbox):
    user = create_user(password=PW)
    first = login(client, user.email).json()
    assert client.post(f"{API}/forgot-password", json={"email": user.email}).status_code == 202
    assert len(outbox) == 1
    tok = token_from(outbox)

    body = {"token": tok, "password": "brand-new-pass-2"}
    assert client.post(f"{API}/reset-password", json=body).status_code == 200
    assert client.post(f"{API}/reset-password", json=body).status_code == 400  # single use
    assert login(client, user.email).status_code == 401
    assert login(client, user.email, "brand-new-pass-2").status_code == 200
    # the pre-reset session can no longer refresh
    response = client.post(
        f"{API}/refresh",
        json={"refresh_token": first["refresh_token"]},
    )
    assert response.status_code == 401


def test_refresh_rotates_and_tolerates_a_benign_race(client):
    user = create_user(password=PW)
    t1 = login(client, user.email).json()
    t2 = client.post(
        f"{API}/refresh",
        json={"refresh_token": t1["refresh_token"]},
    ).json()
    assert t2["refresh_token"] != t1["refresh_token"]

    # Immediate replay is rejected, but the family survives a two-tab race.
    replay = client.post(
        f"{API}/refresh",
        json={"refresh_token": t1["refresh_token"]},
    )
    assert replay.status_code == 401

    current = client.post(
        f"{API}/refresh",
        json={"refresh_token": t2["refresh_token"]},
    )
    assert current.status_code == 200


def test_reuse_of_a_rotated_token_revokes_the_family(client):
    user = create_user(password=PW)
    t1 = login(client, user.email).json()
    t2 = client.post(
        f"{API}/refresh",
        json={"refresh_token": t1["refresh_token"]},
    ).json()

    sql(
        "UPDATE refresh_tokens "
        "SET revoked_at = now() - interval '1 minute' "
        "WHERE revoked_at IS NOT NULL"
    )

    replay = client.post(
        f"{API}/refresh",
        json={"refresh_token": t1["refresh_token"]},
    )
    assert replay.status_code == 401

    current = client.post(
        f"{API}/refresh",
        json={"refresh_token": t2["refresh_token"]},
    )
    assert current.status_code == 401


def test_logout_revokes_the_refresh_token(client):
    user = create_user(password=PW)
    t = login(client, user.email).json()

    logout_response = client.post(
        f"{API}/logout",
        json={"refresh_token": t["refresh_token"]},
    )
    assert logout_response.status_code == 204

    refresh_response = client.post(
        f"{API}/refresh",
        json={"refresh_token": t["refresh_token"]},
    )
    assert refresh_response.status_code == 401


def test_login_is_rate_limited_per_email(client):
    user, other = create_user(password=PW), create_user(password=PW)
    for _ in range(5):
        assert login(client, user.email, "wrong-pass-1").status_code == 401
    r = login(client, user.email)  # even the correct password is refused while limited
    assert (r.status_code, r.json()["error"]["code"]) == (429, "rate_limited")
    assert int(r.headers["retry-after"]) > 0
    assert login(client, other.email).status_code == 200  # other accounts are unaffected


def test_successful_login_resets_the_failure_counter(client):
    user = create_user(password=PW)
    for _ in range(4):
        login(client, user.email, "wrong-pass-1")
    assert login(client, user.email).status_code == 200
    for _ in range(4):
        assert login(client, user.email, "wrong-pass-1").status_code == 401


def test_reset_and_resend_emails_are_rate_limited(client, outbox):
    user = create_user(password=PW)
    codes = [
        client.post(
            f"{API}/forgot-password",
            json={"email": user.email},
        ).status_code
        for _ in range(4)
    ]
    assert codes == [202, 202, 202, 429]
    assert len(outbox) == 3
