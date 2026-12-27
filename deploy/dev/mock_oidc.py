"""A mock "Sign in with Resana" for local runs and CI (never part of a product image).

It serves the OIDC endpoints Tik's web apps and API use: discovery, JWKS, an authorize page with one
button per persona, and the token endpoint (authorization code + PKCE). Tokens are real RS256 JWTs, so
the API verifies them exactly as it verifies Core's. Personas are people of the fictional demo company.
"""

import base64
import hashlib
import html
import json
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

PERSONAS: dict[str, dict[str, Any]] = {
    "usr_negar": {"name": "نگار احمدی", "email": "negar@diginow.example", "org": "org_demo", "staff": False},
    "usr_leila": {"name": "لیلا رضایی", "email": "leila@example.test", "org": None, "staff": False},
    "usr_ops1": {"name": "کارشناس تیک ۱", "email": "ops1@tik.example", "org": None, "staff": True},
    "usr_ops2": {"name": "کارشناس تیک ۲", "email": "ops2@tik.example", "org": None, "staff": True},
}

_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_KID = "mock-" + secrets.token_hex(4)
_codes: dict[str, dict[str, Any]] = {}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwks() -> dict[str, Any]:
    numbers = _key.public_key().public_numbers()

    def n(value: int) -> str:
        return _b64(value.to_bytes((value.bit_length() + 7) // 8, "big"))

    return {"keys": [{"kty": "RSA", "use": "sig", "alg": "RS256", "kid": _KID, "n": n(numbers.n), "e": n(numbers.e)}]}


def make_router(issuer: str, audience: str = "tik") -> APIRouter:
    router = APIRouter()

    @router.get("/.well-known/openid-configuration")
    async def discovery() -> dict[str, Any]:
        return {
            "issuer": issuer,
            "authorization_endpoint": f"{issuer}/oauth/authorize",
            "token_endpoint": f"{issuer}/oauth/token",
            "jwks_uri": f"{issuer}/.well-known/jwks.json",
            "response_types_supported": ["code"],
            "code_challenge_methods_supported": ["S256"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256"],
        }

    @router.get("/.well-known/jwks.json")
    async def keys() -> dict[str, Any]:
        return jwks()

    @router.get("/oauth/authorize", response_class=HTMLResponse)
    async def authorize(request: Request) -> str:
        query = dict(request.query_params)
        buttons = "".join(
            f'<form method="post" action="{issuer}/oauth/authorize"><input type="hidden" name="persona" value="{pid}">'
            + "".join(
                f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(v)}">' for k, v in query.items()
            )
            + f'<button type="submit">{html.escape(p["name"])} ({html.escape(p["email"])})</button></form>'
            for pid, p in PERSONAS.items()
        )
        return f'<!doctype html><meta charset="utf-8"><title>Mock sign in</title><h1>Mock "Sign in with Resana"</h1>{buttons}'

    @router.post("/oauth/authorize")
    async def choose(request: Request, persona: str = Form(...)) -> RedirectResponse:
        form = await request.form()
        if persona not in PERSONAS:
            raise HTTPException(400, "unknown persona")
        code = secrets.token_urlsafe(24)
        _codes[code] = {
            "persona": persona,
            "scope": str(form.get("scope", "openid")),
            "challenge": str(form.get("code_challenge", "")),
            "redirect_uri": str(form.get("redirect_uri", "")),
            "client_id": str(form.get("client_id", "")),
        }
        target = {"code": code, "state": str(form.get("state", ""))}
        return RedirectResponse(f"{form.get('redirect_uri')}?{urlencode(target)}", status_code=303)

    @router.post("/oauth/token")
    async def token(request: Request) -> JSONResponse:
        form = await request.form()
        if form.get("grant_type") != "authorization_code":
            return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)
        issued = _codes.pop(str(form.get("code")), None)
        if issued is None or issued["redirect_uri"] != form.get("redirect_uri"):
            return JSONResponse({"error": "invalid_grant"}, status_code=400)
        verifier = str(form.get("code_verifier", ""))
        if issued["challenge"] and _b64(hashlib.sha256(verifier.encode()).digest()) != issued["challenge"]:
            return JSONResponse({"error": "invalid_grant"}, status_code=400)
        person = PERSONAS[issued["persona"]]
        scope = issued["scope"].split()
        if person["staff"] and "tik.ops:write" not in scope:
            scope.append("tik.ops:write")
        now = int(time.time())
        claims = {
            "iss": issuer,
            "aud": audience,
            "sub": issued["persona"],
            "name": person["name"],
            "email": person["email"],
            "scope": " ".join(scope),
            "iat": now,
            "exp": now + 3600,
            "client_id": issued["client_id"],
        }
        access = jwt.encode(claims, _key, algorithm="RS256", headers={"kid": _KID})
        return JSONResponse(
            {"access_token": access, "token_type": "Bearer", "expires_in": 3600, "scope": claims["scope"]}
        )

    return router


def dev_token(persona: str, issuer: str, audience: str = "tik", scope: str = "") -> str:
    now = int(time.time())
    person = PERSONAS[persona]
    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": persona,
        "name": person["name"],
        "scope": scope,
        "iat": now,
        "exp": now + 3600,
    }
    return jwt.encode(claims, _key, algorithm="RS256", headers={"kid": _KID})


_ = json
