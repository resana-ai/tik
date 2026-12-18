"""The worker's client for Core: parse a document, run a registered prompt (never a model directly)."""

import time
from typing import Any

import anyio
import httpx
import structlog

from tik_checks.settings import Settings

log = structlog.get_logger()


class CoreUnavailable(Exception):
    """Core could not answer now (down, or the file is still being scanned): try again later."""


class Core:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._settings = settings
        self._http = httpx.AsyncClient(
            base_url=str(settings.platform_api_url).rstrip("/"),
            timeout=settings.platform_timeout_seconds,
            transport=transport,
            headers={"User-Agent": "tik-checks"},
        )
        self._token: str | None = None
        self._expires = 0.0
        self._lock = anyio.Lock()

    async def _bearer(self) -> str | None:
        async with self._lock:
            if self._token and time.monotonic() < self._expires - 60:
                return self._token
            if self._settings.platform_token_url is None:
                return None
            response = await self._http.post(
                str(self._settings.platform_token_url),
                data={"grant_type": "client_credentials", "scope": "platform"},
                auth=(self._settings.platform_client_id, self._settings.platform_client_secret.get_secret_value()),
            )
            response.raise_for_status()
            body = response.json()
            self._token, self._expires = (
                str(body["access_token"]),
                time.monotonic() + float(body.get("expires_in", 300)),
            )
            return self._token

    async def parse(self, file_id: str, *, kind: str = "document") -> list[str]:
        """Page texts of a file. An empty list means Core read it and found no text (for example no OCR
        for an image): the check goes to a person. ``CoreUnavailable`` means try again later; either
        way no result is guessed."""
        try:
            token = await self._bearer()
            response = await self._http.post(
                "/documents/parse",
                json={"file_id": file_id, "kind": kind, "retain": True, "locale": "fa"},
                headers={"Authorization": f"Bearer {token}"},
                timeout=self._settings.platform_ai_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise CoreUnavailable("transport") from exc
        if response.status_code == 409 or response.status_code >= 500:
            raise CoreUnavailable(str(response.status_code))
        if response.status_code != 200:
            return []
        body = response.json()
        pages = [str(p) for p in body.get("pages") or []]
        return pages if body.get("status") == "parsed" and any(p.strip() for p in pages) else []

    async def run_prompt(
        self, prompt_id: str, payload: dict[str, Any], *, org_id: str | None = None, locale: str = "fa"
    ) -> tuple[dict[str, Any], str] | None:
        """``(output, prompt_version)`` or ``None`` when no model answers (the callers have a rule-based fallback)."""
        try:
            token = await self._bearer()
            headers = {"Authorization": f"Bearer {token}", **({"X-Resana-Org": org_id} if org_id else {})}
            response = await self._http.post(
                "/ai/chat/completions",
                json={"prompt_id": prompt_id, "input": payload, "locale": locale},
                headers=headers,
                timeout=self._settings.platform_ai_timeout_seconds,
            )
        except httpx.HTTPError:
            return None
        if response.status_code != 200:
            log.info("ai_unavailable", prompt_id=prompt_id, status=response.status_code)
            return None
        body = response.json()
        output = body.get("output")
        return (dict(output), str(body.get("prompt_version", ""))) if isinstance(output, dict) else None

    async def aclose(self) -> None:
        await self._http.aclose()
