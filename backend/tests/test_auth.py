"""Tests of signing in."""

import time
from collections.abc import Callable

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from backend.main import app
from backend.tests.sign_in import PROJECT, signed_in, token


def test_me_is_the_signed_in_user(client: TestClient) -> None:
    reply = client.get("/api/me", headers=signed_in())
    assert reply.status_code == 200
    assert reply.json()["name"] == "Maya Lindqvist"
    assert reply.json()["role"] == "category_manager"
    assert reply.json()["approval_limit_usd"] == "50000.00"


BAD_TOKENS: dict[str, Callable[[], str]] = {
    "malformed": lambda: "not-a-token",
    "expired": lambda: token(exp=1),
    "issued in the future": lambda: token(iat=int(time.time()) + 600),
    "wrong signature": lambda: token(key=ec.generate_private_key(ec.SECP256R1())),
    "unknown key": lambda: token(kid="unknown-key"),
    "wrong algorithm": lambda: token(key="x" * 32, algorithm="HS256"),
    "wrong audience": lambda: token(aud="anon"),
    "wrong issuer": lambda: token(iss=f"{PROJECT}.elsewhere/auth/v1"),
    "unknown user": lambda: token(email="stranger@voltway.example"),
}


@pytest.mark.parametrize("fault", BAD_TOKENS)
def test_bad_sign_ins_are_refused(client: TestClient, fault: str) -> None:
    headers = {"Authorization": f"Bearer {BAD_TOKENS[fault]()}"}
    assert client.get("/api/me", headers=headers).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-token"}])
def test_a_bad_sign_in_uses_no_connection(
    client: TestClient, seeded: Engine, headers: dict[str, str]
) -> None:
    taken: list[object] = []
    event.listen(seeded, "checkout", lambda *connection: taken.append(connection))
    assert client.get("/api/events", headers=headers).status_code == 401
    assert taken == []


def test_a_token_from_a_clock_slightly_ahead_is_accepted(client: TestClient) -> None:
    fresh = token(iat=int(time.time()) + 3)
    reply = client.get("/api/me", headers={"Authorization": f"Bearer {fresh}"})
    assert reply.status_code == 200


def test_every_route_needs_a_sign_in(client: TestClient) -> None:
    routes = [(r.path or "", r.methods) for r in iter_route_contexts(app.routes)]
    assert ("/api/events/{event_id}", {"GET"}) in routes
    for path, methods in routes:
        for method in methods or []:
            assert client.request(method, path).status_code == 401, f"{method} {path}"


def test_an_unreachable_supabase_is_not_a_bad_sign_in(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreachable(_: jwt.PyJWKClient) -> None:
        raise jwt.PyJWKClientConnectionError("no connection")

    monkeypatch.setenv("VITE_SUPABASE_URL", "https://unreachable.supabase.test")
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", unreachable)
    with pytest.raises(jwt.PyJWKClientConnectionError):
        client.get("/api/me", headers=signed_in())
