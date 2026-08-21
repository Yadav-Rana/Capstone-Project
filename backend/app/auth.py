"""Neon Auth bearer-token verification - the identity source for every
endpoint (replaces the X-User-Id header of the early slices).

Neon Auth (the Better-Auth-based flavour: managed `neon_auth` schema, one
auth server PER BRANCH) issues short-lived (15 min) EdDSA/Ed25519 JWTs via
its `/token` endpoint. Verified facts from the dev branch, 2026-08-21:
`iss` and `aud` are both the auth host ORIGIN (scheme://host, no path),
`sub` is the `neon_auth."user".id` uuid, the `kid` matches the key served
at `<auth_url>/.well-known/jwks.json`.

Key handling: PyJWKClient caches the key set for an hour and refetches
once when it meets an unknown `kid`, so key rotation needs no restart. The
fetch is blocking urllib, so it runs in a worker thread.

AUTH_MODE=header keeps the old X-User-Id passthrough for local poking with
curl/Swagger; app startup refuses that mode under APP_ENV=prod.
"""

import asyncio
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError

from .config import get_settings

ALGORITHMS = ["EdDSA"]
CLOCK_LEEWAY_S = 30
_BEARER = {"WWW-Authenticate": "Bearer"}


@lru_cache
def jwks_client() -> PyJWKClient:
    return PyJWKClient(get_settings().auth_jwks_url, cache_jwk_set=True,
                       lifespan=3600, timeout=10)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers=_BEARER)


async def verify_bearer(token: str) -> dict:
    """Signature + iss/aud/exp checks against the selected branch's Neon Auth.
    Returns the verified claims; raises 401 (bad token) or 503 (JWKS
    unreachable - the caller's token may be perfectly fine)."""
    settings = get_settings()
    try:
        key = await asyncio.to_thread(
            jwks_client().get_signing_key_from_jwt, token)
    except PyJWKClientConnectionError as e:
        raise HTTPException(503, f"auth keys unavailable: {e}") from e
    except PyJWKClientError as e:          # unknown kid even after a refresh
        raise _unauthorized(f"invalid token: {e}") from e
    except jwt.InvalidTokenError as e:     # not even a decodable JWT header
        raise _unauthorized(f"invalid token: {e}") from e
    try:
        return jwt.decode(
            token, key.key, algorithms=ALGORITHMS,
            issuer=settings.auth_issuer, audience=settings.auth_issuer,
            leeway=CLOCK_LEEWAY_S,
            options={"require": ["exp", "iat", "sub"]})
    except jwt.InvalidTokenError as e:
        raise _unauthorized(f"invalid token: {e}") from e


async def current_user_id(
    authorization: str | None = Header(None),
    x_user_id: str | None = Header(None, alias="X-User-Id",
                                   include_in_schema=False),
) -> str:
    """FastAPI dependency: the caller's user id (neon_auth."user".id)."""
    if get_settings().auth_mode == "header":
        return x_user_id or "dev-user"
    if not authorization:
        raise _unauthorized("missing bearer token")
    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise _unauthorized("expected 'Authorization: Bearer <token>'")
    claims = await verify_bearer(token)
    if claims.get("banned"):
        raise HTTPException(403, "account is banned")
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub:
        raise _unauthorized("token has no subject")
    return sub
