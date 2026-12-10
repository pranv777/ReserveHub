import uuid

from tests.helpers import count, create_user, make_token

PW = "correct-horse-1"


def register(client, email="New@Example.com", password=PW, **extra):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, **extra},
    )


def test_duplicate_email_is_rejected_case_insensitively(client):
    response = register(client)
    assert response.status_code == 201, response.text

    response = register(client, email="new@example.COM")
    assert (response.status_code, response.json()["error"]["code"]) == (
        409,
        "email_taken",
    )
    assert count("profiles") == 1


def test_register_validation(client):
    assert register(client, password="short").status_code == 422
    assert register(client, email="not-an-email").status_code == 422


def test_login_success_and_failures(client):
    user = create_user(password=PW)
    ok = client.post("/api/v1/auth/login", json={"email": user.email.upper(), "password": PW})
    assert ok.status_code == 200 and ok.json()["user"]["id"] == str(user.id)
    bad = client.post("/api/v1/auth/login", json={"email": user.email, "password": "wrong-pass-1"})
    unknown = client.post("/api/v1/auth/login", json={"email": "no@one.test", "password": PW})
    for r in (bad, unknown):  # identical response: no account enumeration through login
        assert (r.status_code, r.json()["error"]["code"]) == (401, "invalid_credentials")
    assert bad.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_account_without_password_or_disabled_cannot_log_in(client):
    nopw = create_user()
    r = client.post("/api/v1/auth/login", json={"email": nopw.email, "password": PW})
    assert r.status_code == 401
    off = create_user(active=False, password=PW)
    r = client.post("/api/v1/auth/login", json={"email": off.email, "password": PW})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "account_disabled")


def test_token_for_deleted_user_is_rejected(client):
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {make_token(uuid.uuid4())}"})
    assert r.status_code == 401
