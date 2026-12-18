"""HTTP client for the Core Platform API: client-credentials auth, timeouts, bounded retries."""

import re
import time
from datetime import date
from typing import Any
from urllib.parse import quote

import anyio
import httpx
import jwt
import structlog

from tik_api.errors import Problem
from tik_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OtpChallenge,
    ParsedDocument,
    PlatformUser,
    PolicyDecision,
    Rendered,
    StoredFile,
    Upload,
)
from tik_api.settings import Settings

log = structlog.get_logger()
_RETRYABLE = {502, 503, 504}


def _prompt_path(prompt_id: str) -> str:
    """A registered prompt has a fixed product namespace and one variable name."""
    prefix = "prompts/tik/"
    return prefix + _seg(prompt_id.removeprefix(prefix), "prompt_id")


def valid_identifier(value: object) -> bool:
    """Only accept a single Core identifier. Use this before any dependent side effect."""
    return isinstance(value, str) and value not in {".", ".."} and re.fullmatch(r"[a-zA-Z0-9_.:-]+", value) is not None


def _seg(value: str, field: str) -> str:
    """Validate one identifier before constructing a Core request or obtaining a token."""
    if not valid_identifier(value):
        raise Problem(422, "validation-error", f"{field}: invalid identifier")
    return quote(value, safe="")


class HttpPlatform:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._settings = settings
        self._http = httpx.AsyncClient(
            base_url=str(settings.platform_api_url).rstrip("/"),
            timeout=settings.platform_timeout_seconds,
            transport=transport,
            headers={"User-Agent": "tik-api"},
        )
        self._token: str | None = None
        self._token_expires = 0.0
        self._lock = anyio.Lock()
        self._authz_cache: dict[tuple[str, str, str], tuple[bool, float]] = {}
        self._jwks: jwt.PyJWKClient | None = None

    async def _service_token(self) -> str:
        async with self._lock:
            if self._token and time.monotonic() < self._token_expires - 60:
                return self._token
            token_url = self._settings.platform_token_url
            if token_url is None:
                raise Problem(503, "upstream-unavailable", "Resana Core is unavailable", detail="no token url")
            response = await self._http.post(
                str(token_url),
                data={"grant_type": "client_credentials", "scope": "platform"},
                auth=(self._settings.platform_client_id, self._settings.platform_client_secret.get_secret_value()),
            )
            response.raise_for_status()
            body = response.json()
            self._token = str(body["access_token"])
            self._token_expires = time.monotonic() + float(body.get("expires_in", 300))
            return self._token

    async def _call(
        self,
        method: str,
        path: str,
        *,
        idempotent: bool | None = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> Any:
        retries = 2 if (idempotent if idempotent is not None else method in {"GET", "PUT", "DELETE"}) else 0
        extra_headers = kwargs.pop("headers", {})
        for attempt in range(retries + 1):
            try:
                headers = {"Authorization": f"Bearer {await self._service_token()}", **extra_headers}
                response = await self._http.request(
                    method, path, headers=headers, timeout=timeout or self._settings.platform_timeout_seconds, **kwargs
                )
                if response.status_code in _RETRYABLE and attempt < retries:
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                if response.status_code == 404:
                    raise Problem(404, "not-found", "Not found")
                response.raise_for_status()
                return response.json() if response.content else None
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt < retries and isinstance(exc, httpx.TransportError):
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                log.warning("platform_call_failed", path=path, error=type(exc).__name__)
                raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        raise AssertionError("unreachable")  # pragma: no cover

    # --- identity, organisations, authorisation ------------------------------------------
    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        key = (subject, relation, object)
        cached = self._authz_cache.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        body = await self._call(
            "POST",
            "/authz/check",
            idempotent=True,
            json={"subject": subject, "relation": relation, "object": object},
            headers={"X-Resana-Org": object.removeprefix("org:")} if object.startswith("org:") else {},
        )
        allowed = bool(body["allowed"])
        self._authz_cache[key] = (allowed, time.monotonic() + self._settings.authz_cache_seconds)
        if len(self._authz_cache) > 10_000:
            self._authz_cache.clear()
        return allowed

    async def authz_write(self, *, subject: str, relation: str, object: str) -> None:
        self._authz_cache.pop((subject, relation, object), None)
        await self._call(
            "POST",
            "/authz/relations",
            idempotent=True,
            json={"subject": subject, "relation": relation, "object": object},
        )

    async def authz_delete(self, *, subject: str, relation: str, object: str) -> None:
        self._authz_cache.pop((subject, relation, object), None)
        await self._call(
            "DELETE", "/authz/relations", json={"subject": subject, "relation": relation, "object": object}
        )

    async def get_user(self, user_id: str) -> PlatformUser:
        return PlatformUser.model_validate(await self._call("GET", f"/users/{_seg(user_id, 'user_id')}"))

    async def org_profile(self, org_id: str) -> dict[str, Any]:
        body: dict[str, Any] = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}")
        return {
            "name": body.get("name", ""),
            "name_en": body.get("name_en"),
            "verified": bool(body.get("company_verified")),
            "website": body.get("website"),
        }

    async def org_members(self, org_id: str) -> list[OrgMember]:
        body = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}/members")
        return [OrgMember.model_validate(m) for m in body["items"]]

    # --- one-time codes ---------------------------------------------------------------------
    async def send_otp(self, *, destination: str, purpose: str, bind_hash: str, locale: str = "fa") -> OtpChallenge:
        body = await self._call(
            "POST",
            "/otp",
            json={"destination": destination, "purpose": purpose, "bind_hash": bind_hash, "locale": locale},
        )
        return OtpChallenge.model_validate({**body, "id": body.get("otp_id") or body["id"]})

    async def verify_otp(self, *, otp_id: str, code: str) -> str | None:
        body = await self._call("POST", f"/otp/{_seg(otp_id, 'otp_id')}/verify", idempotent=False, json={"code": code})
        return body.get("step_up_token") if body and body.get("verified") else None

    async def check_step_up(self, token: str, *, purpose: str, bind_hash: str | None) -> bool:
        """A step-up token is a Core-signed JWT for this product: purpose and binding must match."""
        settings = self._settings
        if self._jwks is None:
            self._jwks = jwt.PyJWKClient(str(settings.oidc_jwks_url), cache_keys=True, lifespan=300)
        try:
            key = await anyio.to_thread.run_sync(self._jwks.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256", "ES256"],
                audience=settings.oidc_audience,
                issuer=str(settings.oidc_issuer).rstrip("/"),
                options={"require": ["exp", "iat"]},
            )
        except jwt.PyJWTError, jwt.PyJWKClientError:
            return False
        if claims.get("purpose") != f"{settings.platform_client_id}:{purpose}":
            return False
        return bind_hash is None or claims.get("bind") == bind_hash

    # --- comms ------------------------------------------------------------------------------
    async def notify(self, notification: Notification) -> str:
        headers = {"Idempotency-Key": notification.idempotency_key} if notification.idempotency_key else {}
        recipient = notification.recipient
        payload: dict[str, Any] = {
            "kind": notification.kind,
            "title": notification.title,
            "body": notification.body,
            "link": notification.link,
            "org_id": notification.org_id,
        }
        if recipient.user_id:
            payload["user_ids"] = [recipient.user_id]
        else:
            payload["recipient"] = recipient.model_dump(exclude_none=True)
        body = await self._call("POST", "/notifications", idempotent=bool(headers), headers=headers, json=payload)
        return str(body["id"])

    async def send_message(
        self,
        *,
        channel: str,
        to: str,
        body: str,
        subject: str | None = None,
        locale: str = "fa",
        org_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> str:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        result = await self._call(
            "POST",
            "/messages",
            idempotent=bool(headers),
            headers=headers,
            json={
                "channel": channel,
                "to": to,
                "subject": subject,
                "body": body,
                "locale": locale,
                "org_id": org_id,
                "transactional": True,
                "retain_recipient": False,
            },
        )
        return str(result.get("id") or result.get("message_id"))

    # --- files and documents ----------------------------------------------------------------
    async def record_audit(self, events: list[dict[str, Any]]) -> None:
        await self._call("POST", "/audit", idempotent=False, json={"events": events})

    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload:
        body = await self._call(
            "POST",
            "/files",
            params={"for": "service"},  # our own server uploads: a link on Core's internal address
            json={"name": filename, "content_type": content_type, "size": size, "purpose": purpose, "org_id": org_id},
        )
        return Upload.model_validate(body)

    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> StoredFile:
        upload = await self.create_upload(
            filename=filename, content_type=content_type, size=len(data), purpose=purpose, org_id=org_id
        )
        try:
            response = await self._http.put(upload.upload_url, content=data, headers={"Content-Type": content_type})
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (413, 415):
                raise Problem(exc.response.status_code, "file-rejected", "The file was not accepted") from exc
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        except httpx.HTTPError as exc:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        info = await self._call("GET", f"/files/{_seg(upload.file_id, 'file_id')}")
        scan = {"clean": "clean", "infected": "infected"}.get(
            str(info.get("scan_status") or info.get("scan")), "pending"
        )
        return StoredFile(file_id=upload.file_id, scan=scan, content_type=content_type, size=len(data))

    async def fetch_file(self, file_id: str) -> bytes:
        # read by this server, so the link is asked for on Core's internal address
        body = await self._call("GET", f"/files/{_seg(file_id, 'file_id')}/url", params={"ttl": 60, "for": "service"})
        url = str(body["url"])
        try:
            response = await self._http.get(url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        return response.content

    async def delete_file(self, file_id: str) -> None:
        try:
            await self._call("DELETE", f"/files/{_seg(file_id, 'file_id')}")
        except Problem as exc:
            if exc.status != 404:  # already gone is the goal
                raise

    async def parse_document(self, *, file_id: str, kind: str, retain: bool = True) -> ParsedDocument:
        try:
            body = await self._call(
                "POST",
                "/documents/parse",
                idempotent=True,
                timeout=self._settings.platform_ai_timeout_seconds,
                json={"file_id": file_id, "kind": kind, "retain": retain, "locale": "fa"},
            )
        except Problem:
            return ParsedDocument(status="failed")
        pages = [str(p) for p in (body.get("pages") or [])]
        return ParsedDocument(
            status="parsed" if body.get("status") == "parsed" and any(p.strip() for p in pages) else "failed",
            pages=pages,
            language=body.get("language"),
            method=body.get("method"),
        )

    async def render_document(self, *, title: str, html: str, org_id: str | None, idempotency_key: str) -> Rendered:
        body = await self._call(
            "POST",
            "/documents/render",
            idempotent=True,
            timeout=self._settings.platform_ai_timeout_seconds,
            json={"html": html, "title": title, "format": "pdf", "locale": "fa"},
            headers={"Idempotency-Key": idempotency_key, **({"X-Resana-Org": org_id} if org_id else {})},
        )
        return Rendered(file_id=str(body["file_id"]), url=body.get("url"), sha256=body.get("sha256"))

    # --- consent ----------------------------------------------------------------------------
    async def create_grant(
        self, *, user_id: str, org_id: str | None, purpose: str, resource: str, scope: list[str], idempotency_key: str
    ) -> str:
        body = await self._call(
            "POST",
            "/grants",
            idempotent=True,
            json={"user_id": user_id, "org_id": org_id, "purpose": purpose, "resource": resource, "scope": scope},
            headers={"Idempotency-Key": idempotency_key, **({"X-Resana-Org": org_id} if org_id else {})},
        )
        grant_id = (body.get("grant_id") or body.get("id")) if isinstance(body, dict) else None
        if not isinstance(grant_id, str) or len(grant_id) > 40 or not valid_identifier(grant_id):
            raise Problem(503, "upstream-unavailable", "Core did not return a grant")
        return grant_id

    async def revoke_grant(self, grant_id: str) -> None:
        try:
            await self._call("DELETE", f"/grants/{_seg(grant_id, 'grant_id')}")
        except Problem as exc:
            if exc.status != 404:
                raise

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, summary: dict[str, Any], export_file_id: str | None = None
    ) -> None:
        await self._call(
            "POST",
            f"/dsr/{_seg(dsr_id, 'dsr_id')}/result",
            idempotent=True,
            json={"status": status, "summary": summary, "export_file_id": export_file_id},
        )

    # --- billing ----------------------------------------------------------------------------
    async def entitlements(self, org_id: str) -> Entitlements:
        return Entitlements.model_validate(await self._call("GET", "/entitlements", params={"org_id": org_id}))

    async def report_usage(self, *, org_id: str, unit: str, quantity: int, idempotency_key: str) -> None:
        await self._call(
            "POST",
            "/usage",
            idempotent=True,
            headers={"Idempotency-Key": idempotency_key},
            json={"org_id": org_id, "unit": unit, "quantity": quantity},
        )

    # --- agents -----------------------------------------------------------------------------
    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        run_id: str | None,
        arguments: dict[str, Any],
    ) -> PolicyDecision:
        body = await self._call(
            "POST",
            "/policies/check",
            idempotent=True,
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action.removeprefix("tik."),
                "org_id": org_id,
                "run_id": run_id,
                "arguments": arguments,
            },
        )
        decision: PolicyDecision = body["decision"]
        return decision

    async def request_approval(
        self, *, agent: str, on_behalf_of: str, action: str, summary: str, payload: dict[str, Any], org_id: str | None
    ) -> str:
        body = await self._call(
            "POST",
            "/approvals",
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action.removeprefix("tik."),
                "summary": summary,
                "payload": payload,
                "org_id": org_id,
            },
        )
        return str(body.get("approval_id") or body["id"])

    async def decide_approval(self, *, approval_id: str, decision: str, note: str | None = None) -> None:
        await self._call(
            "POST", f"/approvals/{_seg(approval_id, 'approval_id')}/decision", json={"decision": decision, "note": note}
        )

    # --- ai ---------------------------------------------------------------------------------
    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> None:
        await self._call("PUT", f"/ai/prompts/{_prompt_path(prompt_id)}", json=spec)

    async def run_prompt(
        self, *, prompt_id: str, payload: dict[str, Any], org_id: str | None, locale: str = "fa"
    ) -> dict[str, Any] | None:
        try:
            body = await self._call(
                "POST",
                "/ai/chat/completions",
                idempotent=False,
                timeout=self._settings.platform_ai_timeout_seconds,
                json={"prompt_id": prompt_id, "input": payload, "locale": locale},
                headers={"X-Resana-Org": org_id} if org_id else {},
            )
        except Problem as exc:
            log.warning("ai_unavailable", prompt_id=prompt_id, status=exc.status)
            return None
        output = body.get("output") if body else None
        return dict(output) if isinstance(output, dict) else None

    # --- reference data and webhooks ----------------------------------------------------------
    async def holidays(self, *, year: int) -> list[date]:
        try:
            body = await self._call("GET", "/reference/holidays", params={"year": year})
        except Problem:
            return []
        days: list[date] = []
        for item in body.get("items", []):
            try:
                days.append(date.fromisoformat(str(item.get("date") or item.get("gregorian"))[:10]))
            except ValueError:
                continue
        return days

    async def webhooks(self, org_id: str) -> list[dict[str, Any]]:
        body = await self._call("GET", "/webhooks", params={"org_id": org_id})
        return list(body["items"])

    async def create_webhook(self, *, org_id: str, url: str, events: list[str]) -> dict[str, Any]:
        body: dict[str, Any] = await self._call(
            "POST", "/webhooks", json={"org_id": org_id, "url": url, "events": events}
        )
        return body

    async def delete_webhook(self, *, org_id: str, webhook_id: str) -> None:
        await self._call("DELETE", f"/webhooks/{_seg(webhook_id, 'webhook_id')}", params={"org_id": org_id})

    async def test_webhook(self, *, org_id: str, webhook_id: str) -> dict[str, Any]:
        body: dict[str, Any] = await self._call(
            "POST", f"/webhooks/{_seg(webhook_id, 'webhook_id')}/test", json={"org_id": org_id}
        )
        return body

    async def aclose(self) -> None:
        await self._http.aclose()
