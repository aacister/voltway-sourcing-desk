"""Signs tokens as Supabase Auth does, and publishes the key that checks them."""

import json
import time
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

PROJECT = "https://project.supabase.test"
KEY_ID = "test-key"
MAYA = "maya.lindqvist@voltway.example"
TOMAS = "tomas.rivera@voltway.example"
HELEN = "helen.okafor@voltway.example"

_key = ec.generate_private_key(ec.SECP256R1())


def published_keys() -> dict[str, Any]:
    """Return the public key as Supabase publishes it."""
    public = json.loads(ECAlgorithm.to_jwk(_key.public_key()))
    return {"keys": [public | {"kid": KEY_ID, "alg": "ES256", "use": "sig"}]}


def token(
    email: str = MAYA,
    key: ec.EllipticCurvePrivateKey | str = _key,
    kid: str = KEY_ID,
    algorithm: str = "ES256",
    **claims: Any,
) -> str:
    """Return an access token, with any claims replaced."""
    payload = {
        "email": email,
        "aud": "authenticated",
        "iss": f"{PROJECT}/auth/v1",
        "exp": int(time.time()) + 60,
    }
    return jwt.encode(payload | claims, key, algorithm=algorithm, headers={"kid": kid})


def signed_in(email: str = MAYA) -> dict[str, str]:
    """Return the header of a request from a signed-in user."""
    return {"Authorization": f"Bearer {token(email)}"}
