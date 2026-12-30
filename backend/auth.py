"""Checks a Supabase access token."""

from functools import cache

import jwt

from backend.supabase_project import auth_address

ALGORITHM = "ES256"
AUDIENCE = "authenticated"
CLOCK_LEEWAY_SECONDS = 10  # Supabase's clock may run slightly ahead of ours


class InvalidSignIn(Exception):
    """The access token is not a valid sign-in."""


def signed_in_email(token: str) -> str:
    """Return the email address in a valid access token."""
    issuer = auth_address()
    try:
        return jwt.decode(
            token,
            _public_keys(issuer).get_signing_key_from_jwt(token),
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            issuer=issuer,
            leeway=CLOCK_LEEWAY_SECONDS,
            options={"require": ["exp", "email"]},
        )["email"]
    except jwt.PyJWKClientConnectionError:
        raise  # Supabase can't be reached, which says nothing about the token
    except jwt.PyJWTError as error:
        raise InvalidSignIn from error


@cache
def _public_keys(issuer: str) -> jwt.PyJWKClient:
    """Return the client that fetches and caches the project's public keys."""
    return jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json")
