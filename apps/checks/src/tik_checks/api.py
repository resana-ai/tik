"""The checks worker's client for the API's internal routes."""

from typing import Any

import httpx
import structlog

from tik_checks.settings import Settings

log = structlog.get_logger()


class ApiError(Exception):
    def __init__(self, status: int, detail: str = "") -> None:
        super().__init__(f"{status} {detail}")
        self.status = status


class InternalApi:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._http = httpx.AsyncClient(
            base_url=str(settings.api_url).rstrip("/"),
            timeout=20,
            transport=transport,
            headers={"X-Internal-Token": settings.token, "User-Agent": "tik-checks"},
        )
        self._worker_id = settings.worker_id
        # Never forward provider credentials, URLs or customer data to the registry.
        self._adapters = {
            str(p["id"]): str(p["kind"])
            for p in settings.providers
            if p.get("type", "http_json") == "http_json" and not settings.allow_sandbox
        }

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(0, type(exc).__name__) from exc
        if response.status_code == 204:
            return None
        if response.status_code >= 400:
            raise ApiError(response.status_code, response.text[:200])
        return response.json()

    async def claim(self, kinds: list[str] | None = None) -> dict[str, Any] | None:
        job: dict[str, Any] | None = await self._call(
            "POST",
            "/internal/v1/check-jobs/claim",
            json={"worker_id": self._worker_id, "kinds": kinds or [], "adapters": self._adapters},
        )
        return job

    async def result(self, check_id: str, body: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = await self._call("POST", f"/internal/v1/checks/{check_id}/result", json=body)
        return out

    async def providers(self) -> list[dict[str, Any]]:
        body = await self._call("GET", "/internal/v1/providers")
        return list(body["items"])

    async def provider_health(self, provider_id: str, *, ok: bool, latency_ms: int, cost: int = 0) -> None:
        await self._call(
            "POST",
            f"/internal/v1/providers/{provider_id}/health",
            json={"ok": ok, "latency_ms": latency_ms, "cost": cost},
        )

    async def pending_references(self) -> list[dict[str, Any]]:
        body = await self._call("GET", "/internal/v1/references/pending")
        return list(body["items"])

    async def reference_result(self, reference_id: str, body: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = await self._call("POST", f"/internal/v1/references/{reference_id}/summary", json=body)
        return out

    async def summaries_due(self) -> list[dict[str, Any]]:
        body = await self._call("GET", "/internal/v1/references/summaries-due")
        return list(body["items"])

    async def check_references(self, check_id: str) -> dict[str, Any]:
        out: dict[str, Any] = await self._call("GET", f"/internal/v1/checks/{check_id}/references")
        return out

    async def check_summary(self, check_id: str, body: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = await self._call("POST", f"/internal/v1/checks/{check_id}/reference-summary", json=body)
        return out

    async def aclose(self) -> None:
        await self._http.aclose()
