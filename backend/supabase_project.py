"""The Supabase project's address, written only here."""

import os


def auth_address() -> str:
    """Return the address of the project's Auth service, which is also its tokens' issuer."""
    return f"{os.environ['VITE_SUPABASE_URL'].rstrip('/')}/auth/v1"
