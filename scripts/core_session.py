"""Sign people in to a running Resana Core (v2) the way a browser does, and get tokens for Tik's clients.

A development helper for the shared local stack and the live checks: it posts Core's own sign-in and sign-up
forms (a mailed or "texted" six-digit code is read from Mailpit), runs the OAuth code flow with PKCE and
returns an access token. Nothing here is used by the product.

    python scripts/core_session.py token tik-web negar@diginow.example 'Resana-Demo-2026!'
"""

import base64
import hashlib
import os
import re
import secrets
import sys
import time
from urllib.parse import parse_qs, urlparse

import httpx

CORE = os.environ.get("CORE_URL", "http://core.localhost:8080")
MAIL = os.environ.get("MAILPIT_URL", "http://localhost:8025")
REDIRECTS = {
    "tik-web": "http://tik.localhost:3900/api/auth/callback",
    "tik-portal": "http://tik.localhost:3910/api/auth/callback",
}
SCOPES = {
    "tik-web": "openid profile email tik.packages:read tik.requests:read tik.requests:write tik.reports:read tik.consents:write tik.checks:write tik.credentials:read tik.credentials:write tik.shares:write tik.org:write core.me:read core.orgs:read",
    "tik-portal": "openid profile email tik.requests:read tik.consents:write tik.checks:write tik.credentials:read core.me:read",
}


def _csrf(html: str) -> str:
    found = re.search(r'name="csrf" value="([^"]+)"', html)
    if not found:
        raise SystemExit("no csrf field on the page")
    return found.group(1)


def mailed_code(to: str, after: float = 0.0) -> str:
    """The newest six-digit code mailed to an address (a phone number is ``<digits>@sms.localhost``)."""
    with httpx.Client(base_url=MAIL, trust_env=False) as mail:
        for _ in range(60):
            found = mail.get("/api/v1/search", params={"query": f"to:{to}"}).json()
            for message in found.get("messages") or []:
                body = mail.get(f"/api/v1/message/{message['ID']}").json()
                created = body.get("Date") or ""
                match = re.search(r"\b(\d{6})\b", body.get("Text") or "")
                if match and created:
                    return match.group(1)
            time.sleep(0.5)
    raise SystemExit(f"no code mailed to {to}")


def sign_in(email: str, password: str, name: str | None = None) -> httpx.Client:
    """A client holding Core's browser session; the person is created first when Core does not know them."""
    web = httpx.Client(base_url=CORE, follow_redirects=False, trust_env=False, timeout=30)
    signed = web.post("/signin", data={"email": email, "password": password, "csrf": _csrf(web.get("/signin").text)})
    if signed.status_code in (302, 303):
        return web
    sent = web.post(
        "/signup",
        data={
            "name": name or email.split("@")[0],
            "email": email,
            "password": password,
            "csrf": _csrf(web.get("/signup").text),
            "accept": "yes",
        },
    )
    if sent.status_code != 200:
        raise SystemExit(f"sign-up failed: {sent.status_code} {sent.text[:200]}")
    verified = web.post(
        "/signin/code/verify",
        data={"email": email, "code": mailed_code(email), "csrf": _csrf(sent.text), "purpose": "verify"},
    )
    if verified.status_code not in (302, 303):
        raise SystemExit(f"code check failed: {verified.status_code}")
    return web


def token(web: httpx.Client, client_id: str, scope: str | None = None) -> str:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    redirect = REDIRECTS[client_id]
    auth = web.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect,
            "scope": scope or SCOPES[client_id],
            "state": "s",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    if auth.status_code not in (302, 303):
        raise SystemExit(f"authorize failed: {auth.status_code} {auth.text[:300]}")
    code = parse_qs(urlparse(auth.headers["location"]).query)["code"][0]
    answer = web.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect,
            "code_verifier": verifier,
            "client_id": client_id,
        },
    )
    if answer.status_code != 200:
        raise SystemExit(f"token failed: {answer.status_code} {answer.text[:300]}")
    return str(answer.json()["access_token"])


def service_token(client_id: str = "tik", secret: str | None = None, **form: str) -> str:
    answer = httpx.post(
        f"{CORE}/oauth/token",
        data={"grant_type": "client_credentials", "scope": "platform", **form},
        auth=(client_id, secret or f"{client_id}-dev-secret"),
        trust_env=False,
    )
    answer.raise_for_status()
    return str(answer.json()["access_token"])


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "token":
        client, email, password, *rest = args
        print(token(sign_in(email, password, rest[0] if rest else None), client))
    elif command == "service":
        print(service_token(*args))
    else:
        raise SystemExit(__doc__)
