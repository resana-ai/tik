"""JSON Schema of every event this product publishes (``contracts/events/``, attached to releases).

Each entry maps a CloudEvents ``type`` to the Pydantic model of its ``data``. Payloads carry ids,
statuses, counts and times only: never a name, a contact, a result, a national code or an answer
(spec §9 "event contents"). A consumer fetches details through the API with its own permissions.
``external_ref`` is the reference a caller (Kadr, Niroo, Pazira, Fori, an ATS) gave when it asked,
and comes back unchanged on every event about that request.

    python -m tik_api.events.catalog contracts/events
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CheckCompleted(EventData):
    """A check reached a final result; the report and the wallet react, the result stays in the API."""

    check_id: str
    request_id: str
    tenant_id: str | None = None
    type: Literal["identity", "degree", "employment", "certificate", "reference"]
    external_ref: str | None = None
    completed_at: datetime


class ReferenceCompleted(EventData):
    """Progress of the referees of one request (x of y answered)."""

    reference_id: str
    request_id: str
    tenant_id: str
    external_ref: str | None = None
    completed_count: int
    total_count: int


class RequestStatusChanged(EventData):
    """Consent given, declined, expired, cancelled, report ready or delivered."""

    request_id: str
    tenant_id: str
    external_ref: str | None = None
    status: Literal["awaiting_consent", "in_progress", "report_ready", "delivered", "expired", "cancelled"]
    consented_checks: int
    total_checks: int


class ReportReady(EventData):
    """The final report, or a new version of it (after a dispute or when a summary arrives)."""

    report_id: str
    request_id: str
    tenant_id: str
    external_ref: str | None = None
    version: int
    reason: Literal["initial", "dispute_resolved", "summary_added", "candidate_response"]


class CredentialIssued(EventData):
    """A credential entered a person's wallet. Never delivered to an organisation."""

    credential_id: str
    user_id: str
    type: Literal["identity", "degree", "employment", "certificate", "reference_summary"]
    assurance_level: Literal["self_declared", "document_reviewed", "source_verified"]
    visibility: bool
    expires_at: datetime | None = None


class CredentialRevoked(EventData):
    """A credential was revoked, deleted or withdrawn; Core removes its tick from the profile."""

    credential_id: str
    user_id: str
    revoked_at: datetime


EVENTS: dict[str, type[EventData]] = {
    "tik.check.completed": CheckCompleted,
    "tik.reference.completed": ReferenceCompleted,
    "tik.request.status_changed": RequestStatusChanged,
    "tik.report.ready": ReportReady,
    "tik.credential.issued": CredentialIssued,
    "tik.credential.revoked": CredentialRevoked,
}

# events that are about a person's own wallet and never reach an employer's webhook
PERSONAL_EVENTS = frozenset({"tik.credential.issued", "tik.credential.revoked"})


EXAMPLES: dict[str, dict[str, Any]] = {
    "tik.check.completed": {
        "check_id": "chk_01JA5M3K9A",
        "request_id": "vrq_01JA5M3K7P",
        "tenant_id": "org_01J7Q4N8HC",
        "type": "identity",
        "external_ref": "kadr:cand_01J8ZZ4Q2M",
        "completed_at": "2026-10-03T09:14:00Z",
    },
    "tik.reference.completed": {
        "reference_id": "ref_01JA5M3KAA",
        "request_id": "vrq_01JA5M3K7P",
        "tenant_id": "org_01J7Q4N8HC",
        "external_ref": "kadr:cand_01J8ZZ4Q2M",
        "completed_count": 2,
        "total_count": 3,
    },
    "tik.request.status_changed": {
        "request_id": "vrq_01JA5M3K7P",
        "tenant_id": "org_01J7Q4N8HC",
        "external_ref": "kadr:cand_01J8ZZ4Q2M",
        "status": "in_progress",
        "consented_checks": 3,
        "total_checks": 4,
    },
    "tik.report.ready": {
        "report_id": "rpt_01JA6B2C3D",
        "request_id": "vrq_01JA5M3K7P",
        "tenant_id": "org_01J7Q4N8HC",
        "external_ref": "kadr:cand_01J8ZZ4Q2M",
        "version": 1,
        "reason": "initial",
    },
    "tik.credential.issued": {
        "credential_id": "vc_01J9AB12CD",
        "user_id": "usr_01J9AB0000",
        "type": "identity",
        "assurance_level": "source_verified",
        "visibility": False,
        "expires_at": "2028-10-03T09:14:00Z",
    },
    "tik.credential.revoked": {
        "credential_id": "vc_01J9AB12CD",
        "user_id": "usr_01J9AB0000",
        "revoked_at": "2026-11-01T10:00:00Z",
    },
}
SUBJECTS = {
    "tik.check.completed": "vrq_01JA5M3K7P",
    "tik.reference.completed": "vrq_01JA5M3K7P",
    "tik.request.status_changed": "vrq_01JA5M3K7P",
    "tik.report.ready": "vrq_01JA5M3K7P",
    "tik.credential.issued": "usr_01J9AB0000",
    "tik.credential.revoked": "usr_01J9AB0000",
}


def schema_for(event_type: str, model: type[EventData]) -> dict[str, Any]:
    """The contract of one event type: the whole CloudEvent (Core's envelope, pinned type and data), with an example."""
    data = model.model_json_schema()
    defs = data.pop("$defs", {})
    tenant = "personal" if event_type in PERSONAL_EVENTS else EXAMPLES[event_type].get("tenant_id", "org_01J7Q4N8HC")
    example = {
        "specversion": "1.0",
        "id": "evt_01JA6B2C3DEXAMPLE",
        "source": "https://tik.resana.ai",
        "type": event_type,
        "subject": SUBJECTS[event_type],
        "time": "2026-10-05T11:02:00Z",
        "datacontenttype": "application/json",
        "tenantid": tenant,
        "data": EXAMPLES[event_type],
    }
    schema: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://tik.resana.ai/events/{event_type}.json",
        "title": event_type,
        "description": (model.__doc__ or "").strip(),
        "type": "object",
        "required": ["specversion", "id", "source", "type", "time", "tenantid", "data"],
        "properties": {
            "specversion": {"const": "1.0"},
            "id": {"type": "string", "minLength": 1},
            "source": {"type": "string", "minLength": 1, "format": "uri-reference"},
            "type": {"const": event_type},
            "subject": {"type": "string"},
            "time": {"type": "string", "format": "date-time"},
            "datacontenttype": {"const": "application/json"},
            "tenantid": {"type": "string", "minLength": 1},
            "data": data,
        },
        "examples": [example],
    }
    if defs:
        schema["$defs"] = defs
    return schema


def main(out_dir: str = "contracts/events") -> None:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob("*.json"):
        if stale.stem not in EVENTS:
            stale.unlink()
    for event_type, model in sorted(EVENTS.items()):
        (target / f"{event_type}.json").write_text(
            json.dumps(schema_for(event_type, model), indent=2, ensure_ascii=False) + "\n"
        )


if __name__ == "__main__":
    main(*sys.argv[1:])
