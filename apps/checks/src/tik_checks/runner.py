"""The check runner: claim a job from the API, run it against the providers, report the result.

Every outcome is honest. All providers down means the check waits (``awaiting_provider``): never a
guess. A low-confidence document, a name that does not match, a registry that says «no record» and a
university without an official route all go to a person with the facts they need. Only a clear
answer from a source becomes ``source_verified``, and a sandbox answer says so.
"""

import time
from typing import Any

import structlog
from prometheus_client import Counter, Histogram

from tik_checks import documents
from tik_checks.api import ApiError, InternalApi
from tik_checks.core import Core, CoreUnavailable
from tik_checks.providers import registry
from tik_checks.providers.base import Kind, ProviderError
from tik_checks.settings import Settings
from tik_common import universities
from tik_common.names import Match, match_names, match_names_cross, transliterate

log = structlog.get_logger()
JOBS = Counter("tik_checks_jobs_total", "Jobs processed by the worker", ["type", "outcome"])
PROVIDER_CALLS = Histogram("tik_checks_provider_seconds", "Provider call duration", ["provider", "result"])


class Result:
    """A report to the API; ``body`` is exactly a ``ResultIn``."""

    def __init__(self, job: dict[str, Any]) -> None:
        self.job = job
        self.txns: list[dict[str, Any]] = []
        self.sandbox = False

    def body(self, outcome: str, **fields: Any) -> dict[str, Any]:
        environment = "sandbox" if self.sandbox or self.job.get("test_mode") else "production"
        return {
            "job_id": self.job["job_id"],
            "outcome": outcome,
            "environment": environment,
            "txns": self.txns[-10:],
            **fields,
        }


class Runner:
    def __init__(self, api: InternalApi, core: Core, adapters: dict[str, Any], settings: Settings) -> None:
        self.api, self.core, self.adapters, self.settings = api, core, adapters, settings

    async def run_once(self) -> bool:
        job = await self.api.claim(["identity", "degree", "certificate"])
        if job is None:
            return False
        started = time.perf_counter()
        try:
            body = await self.process(job)
        except CoreUnavailable:
            body = {
                "job_id": job["job_id"],
                "outcome": "retry",
                "reason_code": "core_unavailable",
                "environment": "production",
                "txns": [],
            }
        except Exception:  # a bug must not lose the job: it is retried, and the error is logged without data
            log.exception("job_failed", check_id=job["check_id"], type=job["type"])
            body = {
                "job_id": job["job_id"],
                "outcome": "retry",
                "reason_code": "worker_error",
                "environment": "production",
                "txns": [],
            }
        try:
            await self.api.result(job["check_id"], body)
        except ApiError as exc:
            log.warning(
                "result_not_taken", check_id=job["check_id"], status=exc.status
            )  # e.g. consent revoked meanwhile (410)
        JOBS.labels(job["type"], body["outcome"]).inc()
        log.info(
            "job_done",
            check_id=job["check_id"],
            type=job["type"],
            outcome=body["outcome"],
            ms=round((time.perf_counter() - started) * 1000),
        )
        return True

    async def process(self, job: dict[str, Any]) -> dict[str, Any]:
        handler = {"identity": self.identity, "degree": self.degree, "certificate": self.certificate}[job["type"]]
        out: dict[str, Any] = await handler(job, Result(job))
        return out

    # --- providers with failover -------------------------------------------------------------------
    async def call(self, result: Result, kind: Kind, method: str, rows: list[dict[str, Any]], **kwargs: Any) -> Any:
        """The first healthy provider of a kind that answers; ``None`` when none does (all down)."""
        for adapter in registry.ordered(self.adapters, rows, kind):
            started = time.perf_counter()
            try:
                answer = await getattr(adapter, method)(key=f"{result.job['idempotency_key']}:{adapter.id}", **kwargs)
            except ProviderError as exc:
                ms = round((time.perf_counter() - started) * 1000)
                PROVIDER_CALLS.labels(adapter.id, exc.code).observe(ms / 1000)
                result.txns.append(
                    {
                        "provider": adapter.id,
                        "kind": kind,
                        "result_code": exc.code,
                        "latency_ms": ms,
                        "attempt": result.job["attempt"],
                        "environment": "sandbox" if adapter.sandbox else "production",
                    }
                )
                await self.api.provider_health(adapter.id, ok=False, latency_ms=ms)
                if not exc.transient:
                    log.warning("provider_refused", provider=adapter.id, code=exc.code)
                continue
            ms = round((time.perf_counter() - started) * 1000)
            PROVIDER_CALLS.labels(adapter.id, answer.code).observe(ms / 1000)
            result.sandbox = result.sandbox or answer.sandbox
            result.txns.append(
                {
                    "provider": adapter.id,
                    "kind": kind,
                    "result_code": answer.code,
                    "cost": answer.cost,
                    "latency_ms": ms,
                    "attempt": result.job["attempt"],
                    "environment": "sandbox" if answer.sandbox else "production",
                }
            )
            await self.api.provider_health(adapter.id, ok=True, latency_ms=ms, cost=answer.cost)
            return answer
        return None

    # --- identity ---------------------------------------------------------------------------------------
    async def identity(self, job: dict[str, Any], result: Result) -> dict[str, Any]:
        data = job["inputs"]
        rows = await self.api.providers()
        match = await self.call(
            result, "identity_match", "match", rows, national_id=data["national_id"], mobile=data["mobile"]
        )
        if match is None:  # every provider is down or none is configured: wait honestly
            return result.body("awaiting_provider", reason_code="provider_unavailable", retry_after_seconds=300)
        if not match.matched:
            reason = "not_found" if match.code == "unknown_national_id" else "mobile_mismatch"
            return result.body(
                "completed",
                result="unable_to_verify",
                method="provider_match",
                assurance_level="self_declared",
                source=match.provider,
                reason_code=reason,
            )
        inquiry = await self.call(
            result,
            "identity_inquiry",
            "inquire",
            rows,
            national_id=data["national_id"],
            expected_name=data.get("expected_name"),
            birth_date=None,
        )
        if inquiry is None:
            return result.body("awaiting_provider", reason_code="provider_unavailable", retry_after_seconds=300)
        if not inquiry.found:
            return result.body(
                "manual_review", ops_kind="identity_fallback_review", ops_context={"reason": "no_inquiry_record"}
            )
        source = f"{match.provider}+{inquiry.provider}"
        name_match = Match.EXACT
        if data.get("card_files"):
            card = await self.read_card(data["card_files"])
            if card is None:  # no OCR, or it could not read: a person looks at the card
                return result.body(
                    "manual_review",
                    ops_kind="identity_fallback_review",
                    ops_context={"reason": "card_unreadable", "files": data["card_files"]},
                )
            if card.confidence < 1.0 or card.national_id != data["national_id"]:
                return result.body(
                    "manual_review",
                    ops_kind="identity_fallback_review",
                    ops_context={
                        "reason": "card_low_confidence",
                        "confidence": card.confidence,
                        "files": data["card_files"],
                    },
                )
            name_match = match_names(card.full_name, inquiry.full_name)
        elif data.get("expected_name"):
            name_match = match_names(str(data["expected_name"]), inquiry.full_name)
        if name_match is Match.MISMATCH:  # never decide a person's identity on a name that does not fit
            return result.body(
                "manual_review",
                ops_kind="identity_fallback_review",
                ops_context={"reason": "name_mismatch", "files": data.get("card_files", [])},
            )
        verified = {"name_fa": inquiry.full_name}
        name_en = (data.get("name_en") or "").strip()
        proposals = transliterate(inquiry.full_name).forms
        if name_en and (name_en in proposals or match_names_cross(inquiry.full_name, name_en) is not Match.MISMATCH):
            verified["name_en"] = name_en  # only a valid spelling of this name (spec §3 "English name")
        elif proposals and transliterate(inquiry.full_name).source == "table":
            verified["name_en"] = proposals[0]
        return result.body(
            "completed",
            result="verified",
            method="provider_match",
            assurance_level="source_verified",
            source=source,
            verified=verified,
            matches={"name": name_match.value},
        )

    async def read_card(self, files: list[str]) -> documents.CardFields | None:
        pages: list[str] = []
        for file_id in files:
            pages += await self.core.parse(file_id, kind="national_card")
        if not any(p.strip() for p in pages):
            return None
        return documents.extract_national_card(pages)

    # --- degree -----------------------------------------------------------------------------------------
    async def degree(self, job: dict[str, Any], result: Result) -> dict[str, Any]:
        data = job["inputs"]
        named, target = universities.resolve(str(data.get("institution", "")))
        context: dict[str, Any] = {
            "university": data.get("institution"),
            "send_to": target.name_fa if target else None,
            "files": data.get("files", []),
        }
        if named is not None and named.closed and target is None:
            return result.body(
                "completed",
                result="unable_to_verify",
                method="official_registry",
                assurance_level="self_declared",
                source="registry",
                reason_code="university_closed",
            )
        if target is not None and data.get("files"):
            try:
                pages: list[str] = []
                for file_id in data["files"]:
                    pages += await self.core.parse(file_id, kind="degree")
                fields = documents.extract_degree(pages, [target.name_fa, *target.aliases]) if pages else None
                context["document_readable"] = bool(fields)
                if fields:
                    context["document_confidence"] = fields.confidence
                    context["document_number"] = fields.number
            except CoreUnavailable:
                context["document_readable"] = None
        rows = await self.api.providers()
        answer = await self.call(
            result,
            "degree_registry",
            "verify",
            rows,
            university_id=target.id if target else "",
            degree_number=data.get("degree_number"),
            level=str(data.get("degree", "")),
            field=str(data.get("field", "")),
            graduation_year=str(data.get("graduation_year", "")),
            holder_name=None,
        )
        if (
            answer is None or answer.status == "no_route"
        ):  # no official route: a person writes to the university with the signed authorisation
            return result.body(
                "manual_review", ops_kind="degree_inquiry", ops_context=context | {"route": "letter_with_authorisation"}
            )
        if answer.status == "not_found":  # a negative needs two people: never automatic
            return result.body(
                "manual_review", ops_kind="degree_inquiry", ops_context=context | {"registry": "no_record"}
            )
        claimed = {k: str(data[k]) for k in ("degree", "field", "graduation_year") if data.get(k)}
        verified = {"institution": (target.name_fa if target else str(data.get("institution", "")))} | {
            k: answer.verified.get(k, v) for k, v in claimed.items()
        }
        differs = any(answer.verified.get(k, v) != v for k, v in claimed.items())
        return result.body(
            "completed",
            result="discrepancy" if differs else "verified",
            method="official_registry",
            assurance_level="source_verified",
            source=answer.provider,
            verified=verified,
        )

    # --- certificate ------------------------------------------------------------------------------------
    async def certificate(self, job: dict[str, Any], result: Result) -> dict[str, Any]:
        data = job["inputs"]
        rows = await self.api.providers()
        answer = await self.call(
            result,
            "certificate_verifier",
            "verify",
            rows,
            reference=data.get("verification_ref", ""),
            name=data.get("name", ""),
            issuer=data.get("issuer", ""),
            holder_name=None,
        )
        if answer is None:
            return result.body(
                "manual_review",
                ops_kind="document_review",
                ops_context={"type": "certificate", "reason": "no_verifier", "reference": data.get("verification_ref")},
            )
        if answer.status in {"not_found"}:
            return result.body(
                "manual_review",
                ops_kind="document_review",
                ops_context={"type": "certificate", "registry": "no_record"},
            )
        verified = {
            k: v
            for k, v in {
                "name": data.get("name"),
                "issuer": data.get("issuer"),
                "issued_on": data.get("issued_on"),
                "expires_on": data.get("expires_on"),
            }.items()
            if v
        }
        return result.body(
            "completed",
            result="discrepancy" if answer.status == "mismatch" else "verified",
            method="official_registry",
            assurance_level="source_verified",
            source=answer.provider,
            verified=verified,
        )
