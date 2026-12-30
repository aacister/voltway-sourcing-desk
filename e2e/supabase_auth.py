"""A stand-in for Supabase Auth, used by the dashboard and the backend in place of the real one."""

import json
import os
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.supabase_project import auth_address
from backend.tests.sign_in import published_keys, token

HOUR = 3600
# supabase-js reads an error's code only when this header is on the reply
API_VERSION = {"X-Supabase-Api-Version": "2024-01-01"}
USERS = json.loads(Path("data/users.json").read_text(encoding="utf-8"))
EMAILS = {user["email"] for user in USERS}

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=list(API_VERSION),
)


@app.get("/auth/v1/.well-known/jwks.json")
def keys() -> dict[str, Any]:
    """Publish the public key."""
    return published_keys()


@app.post("/auth/v1/token")
async def sign_in(request: Request) -> Response:
    """Sign a user in with the tests' password."""
    form = await request.json()
    email = form.get("email")
    if email not in EMAILS or form.get("password") != os.environ["USER_PASSWORD"]:
        problem = {"code": "invalid_credentials", "message": "Invalid login credentials"}
        return JSONResponse(problem, status_code=400, headers=API_VERSION)
    expires_at = int(time.time()) + HOUR
    issuer = auth_address()
    return JSONResponse(
        {
            "access_token": token(email, iss=issuer, exp=expires_at),
            "refresh_token": "unused",
            "token_type": "bearer",
            "expires_in": HOUR,
            "expires_at": expires_at,
            "user": {"id": email, "email": email, "aud": "authenticated"},
        }
    )


@app.post("/auth/v1/logout", status_code=204)
def sign_out() -> None:
    """Accept a sign-out."""
