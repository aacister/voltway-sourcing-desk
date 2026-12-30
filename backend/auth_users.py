"""Sets up the users' sign-ins in Supabase Auth."""

import os
from collections.abc import Sequence

import httpx2

from backend.supabase_project import auth_address

USERS_PATH = "/admin/users"


def admin_client() -> httpx2.Client:
    """Return a client that may manage the project's users."""
    headers = {"apikey": os.environ["SUPABASE_SECRET_KEY"]}
    return httpx2.Client(base_url=auth_address(), headers=headers)


def save_users(client: httpx2.Client, emails: Sequence[str], password: str) -> None:
    """Create each user, or reset the password of one who already exists."""
    found = client.get(USERS_PATH, params={"per_page": 1000}).raise_for_status().json()["users"]
    ids = {user["email"]: user["id"] for user in found}
    for email in emails:
        if email in ids:
            reply = client.put(f"{USERS_PATH}/{ids[email]}", json={"password": password})
        else:
            new_user = {"email": email, "password": password, "email_confirm": True}
            reply = client.post(USERS_PATH, json=new_user)
        reply.raise_for_status()
