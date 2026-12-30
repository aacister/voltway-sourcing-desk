"""Tests of setting up sign-ins, against a stand-in for Supabase's admin API."""

import json

import httpx2
import pytest

from backend.auth_users import admin_client, save_users


def test_new_users_are_created_and_known_ones_updated() -> None:
    calls = []

    def supabase(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            return httpx2.Response(200, json={"users": [{"id": "1", "email": "old@v.example"}]})
        calls.append((request.method, request.url.path, json.loads(request.content)))
        return httpx2.Response(200, json={})

    transport = httpx2.MockTransport(supabase)
    with httpx2.Client(base_url="https://project.test/auth/v1", transport=transport) as client:
        save_users(client, ["old@v.example", "new@v.example"], "secret")
    assert calls == [
        ("PUT", "/auth/v1/admin/users/1", {"password": "secret"}),
        (
            "POST",
            "/auth/v1/admin/users",
            {"email": "new@v.example", "password": "secret", "email_confirm": True},
        ),
    ]


def test_a_refusal_stops_the_seeding() -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(403))
    with (
        httpx2.Client(base_url="https://project.test", transport=transport) as client,
        pytest.raises(httpx2.HTTPStatusError),
    ):
        save_users(client, ["new@v.example"], "secret")


def test_the_admin_client_uses_the_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITE_SUPABASE_URL", "https://project.test/")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "the-key")
    with admin_client() as client:
        assert client.headers["apikey"] == "the-key"
        assert client.base_url == "https://project.test/auth/v1/"
