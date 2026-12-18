"""A generic adapter for a licensed provider that speaks JSON over HTTPS.

It is configuration, not a vendor: ``TIK_CHECKS_PROVIDERS`` names the endpoint and key of a provider
Tik has a contract and a licence with, and how its answer maps to ours (``yes_path``, ``name_paths``).
There is no such provider in this repository: the real ones are selected by configuration after the
contracts are signed (spec §8, §13), and each is tested with a recorded contract before it is enabled.
"""

from typing import Any

import httpx

from tik_checks.providers.base import (
    CertificateAnswer,
    DegreeAnswer,
    InquiryAnswer,
    MatchAnswer,
    ProviderError,
)


def _dig(data: Any, path: str | None) -> Any:
    for part in (path or "").split("."):
        if not part:
            continue
        data = data.get(part) if isinstance(data, dict) else None
    return data


class HttpJsonProvider:
    """``config``: id, kind, base_url, api_key, path, yes_path, yes_value, name_paths, timeout, cost."""

    sandbox = False

    def __init__(self, config: dict[str, Any], client: httpx.AsyncClient | None = None) -> None:
        self.config = config
        self.id = str(config["id"])
        self.kind = str(config["kind"])
        self._client = client

    async def _post(self, body: dict[str, Any], key: str) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.config.get('api_key', '')}", "Idempotency-Key": key}
        try:
            async with self._client or httpx.AsyncClient(timeout=float(self.config.get("timeout", 8))) as client:
                response = await client.post(
                    str(self.config["base_url"]).rstrip("/") + str(self.config.get("path", "")),
                    json=body,
                    headers=headers,
                )
        except httpx.TransportError as exc:
            raise ProviderError("transport", transient=True) from exc
        if response.status_code in {429, 500, 502, 503, 504}:
            raise ProviderError(f"http_{response.status_code}", transient=True)
        if response.status_code >= 400:
            raise ProviderError(f"http_{response.status_code}", transient=False)
        data = response.json()
        return data if isinstance(data, dict) else {}

    async def match(self, *, national_id: str, mobile: str, key: str) -> MatchAnswer:
        data = await self._post({"national_id": national_id, "mobile": mobile}, key)
        matched = (
            str(_dig(data, self.config.get("yes_path", "matched"))).lower()
            == str(self.config.get("yes_value", "true")).lower()
        )
        return MatchAnswer(
            self.id,
            "matched" if matched else "mobile_mismatch",
            matched=matched,
            cost=int(self.config.get("cost", 0)),
            txn_id=str(_dig(data, "txn_id") or ""),
        )

    async def inquire(
        self, *, national_id: str, expected_name: str | None, birth_date: str | None, key: str
    ) -> InquiryAnswer:
        data = await self._post({"national_id": national_id, **({"birth_date": birth_date} if birth_date else {})}, key)
        paths = self.config.get("name_paths", {"first": "first_name", "last": "last_name"})
        first, last = str(_dig(data, paths["first"]) or ""), str(_dig(data, paths["last"]) or "")
        return InquiryAnswer(
            self.id,
            "found" if first or last else "not_found",
            found=bool(first or last),
            first_name=first,
            last_name=last,
            cost=int(self.config.get("cost", 0)),
            txn_id=str(_dig(data, "txn_id") or ""),
        )

    async def verify(self, **kwargs: Any) -> DegreeAnswer | CertificateAnswer:  # pragma: no cover - needs a contract
        raise ProviderError("not_configured", transient=False)
