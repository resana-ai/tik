"""In-process stand-in for Resana Core, for tests and standalone runs (``TIK_PLATFORM_MODE=fake``).

Deterministic: the OTP code is always 123456, files and grants live in memory, every call is
recorded in ``calls`` so tests assert what the product asked Core to do. ``ai`` answers from
``ai_outputs`` (a stub of Core's AI API: tests set what a model "said"); with none set it behaves
like Core with no model key and returns ``None``, which is the path the live stack exercises.
"""

import hashlib
from datetime import UTC, date, datetime, timedelta
from typing import Any

import structlog

from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OrgRef,
    OtpChallenge,
    ParsedDocument,
    PlatformUser,
    PolicyDecision,
    Rendered,
    StoredFile,
    Upload,
)

log = structlog.get_logger()
DEV_OTP_CODE = "123456"

DEFAULT_PERSONAS: dict[str, dict[str, set[str]]] = {
    "usr_demo_admin": {"org_demo": {"owner", "admin"}},
    "usr_demo_member": {"org_demo": {"member"}},
}


class FakePlatform:
    def __init__(
        self,
        personas: dict[str, dict[str, set[str]]] | None = None,
        names: dict[str, str] | None = None,
        orgs: dict[str, str] | None = None,
        entitlements: Entitlements | None = None,
        phones: dict[str, str] | None = None,
    ) -> None:
        self.personas = {
            s: {o: set(r) for o, r in by_org.items()} for s, by_org in (personas or DEFAULT_PERSONAS).items()
        }
        self.names = dict(names or {"usr_demo_admin": "نگار احمدی", "usr_demo_member": "رضا کریمی"})
        self.orgs = dict(orgs or {"org_demo": "دیجی‌نو"})
        self.phones = dict(phones or {})
        self.plan = entitlements or Entitlements(
            plan="team",
            limits={"checks_included": -1, "members": 5, "api_keys": 1},
            features=["api", "webhooks", "reports"],
        )
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.files: dict[str, dict[str, Any]] = {}
        self.otps: dict[str, dict[str, Any]] = {}
        self.grants: dict[str, dict[str, Any]] = {}
        self._grant_keys: dict[str, str] = {}
        self.messages: list[dict[str, Any]] = []
        self.notifications: list[Notification] = []
        self.approvals: dict[str, dict[str, Any]] = {}
        self.usage: list[dict[str, Any]] = []
        self.prompts: dict[str, dict[str, Any]] = {}
        self.ai_outputs: dict[str, dict[str, Any] | list[dict[str, Any]]] = {}
        self.parse_pages: dict[str, list[str]] = {}  # file_id → page text, set by tests
        self.policy: PolicyDecision = "allow"
        self.policy_calls: list[dict[str, Any]] = []
        self.webhook_rows: list[dict[str, Any]] = []
        self.holiday_days: list[date] = []
        self.scan_result: str = "clean"
        self.core_down = False
        self.audit_events: list[dict[str, Any]] = []

    def _record(self, name: str, **data: Any) -> None:
        if self.core_down:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable")
        self.calls.append((name, data))

    def called(self, name: str) -> list[dict[str, Any]]:
        return [data for call, data in self.calls if call == name]

    # --- identity -----------------------------------------------------------------------------
    def _relations(self, sub: str, obj: str) -> set[str]:
        by_obj = self.personas.get(sub, {})
        org = obj.removeprefix("org:")
        if obj.startswith("org:"):
            return by_obj.get(org, set())
        return by_obj.get(obj, set())

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        sub = subject.removeprefix("user:")
        have = self._relations(sub, object)
        return (relation == "member" and bool(have)) or relation in have

    async def authz_write(self, *, subject: str, relation: str, object: str) -> None:
        self._record("authz_write", subject=subject, relation=relation, object=object)
        self.personas.setdefault(subject.removeprefix("user:"), {}).setdefault(object.removeprefix("org:"), set()).add(
            relation
        )

    async def authz_delete(self, *, subject: str, relation: str, object: str) -> None:
        self._record("authz_delete", subject=subject, relation=relation, object=object)
        self.personas.get(subject.removeprefix("user:"), {}).get(object.removeprefix("org:"), set()).discard(relation)

    async def get_user(self, user_id: str) -> PlatformUser:
        if user_id not in self.names:
            raise Problem(404, "not-found", "Not found")
        orgs = [
            OrgRef(id=o, name=self.orgs.get(o, o), role=sorted(r)[0] if r else None)
            for o, r in self.personas.get(user_id, {}).items()
            if o.startswith("org_")
        ]
        return PlatformUser(
            id=user_id,
            name=self.names[user_id],
            email=f"{user_id}@example.test",
            phone=self.phones.get(user_id),
            orgs=orgs,
        )

    async def org_profile(self, org_id: str) -> dict[str, Any]:
        return {"name": self.orgs.get(org_id, org_id), "name_en": None, "verified": True, "website": None}

    async def org_members(self, org_id: str) -> list[OrgMember]:
        return [
            OrgMember(user_id=s, name=self.names.get(s, s), role=sorted(by[org_id])[0])
            for s, by in self.personas.items()
            if by.get(org_id)
        ]

    # --- one-time codes -----------------------------------------------------------------------
    async def send_otp(self, *, destination: str, purpose: str, bind_hash: str, locale: str = "fa") -> OtpChallenge:
        self._record("send_otp", destination=destination, purpose=purpose, bind_hash=bind_hash)
        otp_id = new_id("otp")
        self.otps[otp_id] = {"destination": destination, "purpose": purpose, "bind": bind_hash, "tries": 0}
        tail = destination[-4:] if len(destination) >= 4 else "***"
        return OtpChallenge(
            id=otp_id, expires_at=datetime.now(UTC) + timedelta(minutes=5), destination_masked=f"***{tail}"
        )

    async def verify_otp(self, *, otp_id: str, code: str) -> str | None:
        otp = self.otps.get(otp_id)
        if otp is None or code != DEV_OTP_CODE:
            if otp is not None:
                otp["tries"] += 1
            return None
        return f"stepup.{otp['purpose']}.{otp['bind']}.{hashlib.sha256(otp_id.encode()).hexdigest()[:8]}"

    async def check_step_up(self, token: str, *, purpose: str, bind_hash: str | None) -> bool:
        parts = token.split(".")
        if len(parts) != 4 or parts[0] != "stepup" or parts[1] != purpose:
            return False
        return bind_hash is None or parts[2] == bind_hash

    # --- comms --------------------------------------------------------------------------------
    async def notify(self, notification: Notification) -> str:
        self._record("notify", kind=notification.kind)
        self.notifications.append(notification)
        return new_id("ntf")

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
        self._record("send_message", channel=channel)
        message_id = new_id("msg")
        self.messages.append(
            {"id": message_id, "channel": channel, "to": to, "body": body, "subject": subject, "key": idempotency_key}
        )
        return message_id

    # --- files and documents ------------------------------------------------------------------
    async def record_audit(self, events: list[dict[str, Any]]) -> None:
        self._record("record_audit", count=len(events))
        self.audit_events.extend(events)

    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload:
        file_id = new_id("file")
        self.files[file_id] = {"name": filename, "type": content_type, "size": size, "purpose": purpose, "data": b""}
        return Upload(
            file_id=file_id,
            upload_url=f"http://core.test/files/{file_id}",
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )

    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> StoredFile:
        self._record("store_file", purpose=purpose)
        file_id = new_id("file")
        self.files[file_id] = {
            "name": filename,
            "type": content_type,
            "size": len(data),
            "purpose": purpose,
            "data": data,
        }
        return StoredFile(file_id=file_id, scan=self.scan_result, content_type=content_type, size=len(data))

    async def fetch_file(self, file_id: str) -> bytes:
        if file_id not in self.files:
            raise Problem(404, "not-found", "Not found")
        return bytes(self.files[file_id]["data"])

    async def delete_file(self, file_id: str) -> None:
        self._record("delete_file", file_id=file_id)
        self.files.pop(file_id, None)

    async def parse_document(self, *, file_id: str, kind: str, retain: bool = True) -> ParsedDocument:
        self._record("parse_document", file_id=file_id, kind=kind)
        pages = self.parse_pages.get(file_id)
        if pages is None:
            data = self.files.get(file_id, {}).get("data", b"")
            pages = (
                [data.decode("utf-8", "ignore")]
                if self.files.get(file_id, {}).get("type", "").startswith("text/")
                else []
            )
        if not any(p.strip() for p in pages):
            return ParsedDocument(status="failed")
        return ParsedDocument(status="parsed", pages=pages, language="fa", method="text")

    async def render_document(self, *, title: str, html: str, org_id: str | None, idempotency_key: str) -> Rendered:
        self._record("render_document", title=title)
        file_id = new_id("file")
        self.files[file_id] = {
            "name": f"{title}.pdf",
            "type": "application/pdf",
            "size": len(html),
            "purpose": "report",
            "data": html.encode(),
        }
        return Rendered(file_id=file_id, url=f"http://core.test/files/{file_id}/content")

    # --- consent ------------------------------------------------------------------------------
    async def create_grant(
        self, *, user_id: str, org_id: str | None, purpose: str, resource: str, scope: list[str], idempotency_key: str
    ) -> str:
        self._record("create_grant", user_id=user_id, purpose=purpose)
        payload = {
            "user_id": user_id,
            "org_id": org_id,
            "purpose": purpose,
            "resource": resource,
            "scope": scope,
        }
        if previous := self._grant_keys.get(idempotency_key):
            if any(self.grants[previous][k] != v for k, v in payload.items()):
                raise Problem(422, "idempotency-key-reused", "The grant details changed")
            return previous
        grant_id = new_id("grt")
        self.grants[grant_id] = {**payload, "revoked": False}
        self._grant_keys[idempotency_key] = grant_id
        return grant_id

    async def revoke_grant(self, grant_id: str) -> None:
        self._record("revoke_grant", grant_id=grant_id)
        if grant_id in self.grants:
            self.grants[grant_id]["revoked"] = True

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, summary: dict[str, Any], export_file_id: str | None = None
    ) -> None:
        self._record("report_dsr_result", dsr_id=dsr_id, status=status, summary=summary)

    # --- billing ------------------------------------------------------------------------------
    async def entitlements(self, org_id: str) -> Entitlements:
        return self.plan

    async def report_usage(self, *, org_id: str, unit: str, quantity: int, idempotency_key: str) -> None:
        self._record("report_usage", unit=unit)
        if all(u["key"] != idempotency_key for u in self.usage):
            self.usage.append({"org_id": org_id, "unit": unit, "quantity": quantity, "key": idempotency_key})

    # --- agents -------------------------------------------------------------------------------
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
        self._record("policy_check", action=action)
        self.policy_calls.append({"action": action, "run_id": run_id, "arguments": arguments})
        return self.policy

    async def request_approval(
        self, *, agent: str, on_behalf_of: str, action: str, summary: str, payload: dict[str, Any], org_id: str | None
    ) -> str:
        self._record("request_approval", action=action)
        approval_id = new_id("apr")
        self.approvals[approval_id] = {
            "action": action,
            "summary": summary,
            "payload": payload,
            "status": "pending",
            "org_id": org_id,
        }
        return approval_id

    async def decide_approval(self, *, approval_id: str, decision: str, note: str | None = None) -> None:
        self._record("decide_approval", approval_id=approval_id, decision=decision)
        if approval_id in self.approvals:
            self.approvals[approval_id]["status"] = decision

    # --- ai -----------------------------------------------------------------------------------
    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> None:
        self._record("register_prompt", prompt_id=prompt_id)
        self.prompts[prompt_id] = spec

    async def run_prompt(
        self, *, prompt_id: str, payload: dict[str, Any], org_id: str | None, locale: str = "fa"
    ) -> dict[str, Any] | None:
        self._record("run_prompt", prompt_id=prompt_id, payload=payload)
        out = self.ai_outputs.get(prompt_id)
        if isinstance(out, list):
            return out.pop(0) if out else None
        return out

    # --- reference data and webhooks ----------------------------------------------------------
    async def holidays(self, *, year: int) -> list[date]:
        return list(self.holiday_days)

    async def webhooks(self, org_id: str) -> list[dict[str, Any]]:
        return [w for w in self.webhook_rows if w["org_id"] == org_id]

    async def create_webhook(self, *, org_id: str, url: str, events: list[str]) -> dict[str, Any]:
        row = {"id": new_id("whk"), "org_id": org_id, "url": url, "events": events, "secret": "whsec_dev_only"}
        self.webhook_rows.append(row)
        return row

    async def delete_webhook(self, *, org_id: str, webhook_id: str) -> None:
        self.webhook_rows = [w for w in self.webhook_rows if w["id"] != webhook_id]

    async def test_webhook(self, *, org_id: str, webhook_id: str) -> dict[str, Any]:
        return {"delivered": True, "status": 200}

    async def aclose(self) -> None:
        return None
