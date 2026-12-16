"""Resana Core Platform API (``/platform/v1``): the only way this product reaches identity,
organisations and authorisation, consent, comms, files, documents, billing, AI and agents.

``get_platform`` returns the app-wide client: :class:`HttpPlatform` against the shared Core,
:class:`FakePlatform` for tests and standalone runs (``TIK_PLATFORM_MODE=fake``).
"""

from datetime import date
from typing import Any, Protocol

from fastapi import Request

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


class Platform(Protocol):
    # identity, organisations and authorisation
    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool: ...
    async def authz_write(self, *, subject: str, relation: str, object: str) -> None: ...
    async def authz_delete(self, *, subject: str, relation: str, object: str) -> None: ...
    async def get_user(self, user_id: str) -> PlatformUser: ...
    async def org_profile(self, org_id: str) -> dict[str, Any]: ...
    async def org_members(self, org_id: str) -> list[OrgMember]: ...
    # one-time codes bound to an action, for people with and without an account
    async def send_otp(self, *, destination: str, purpose: str, bind_hash: str, locale: str = "fa") -> OtpChallenge: ...
    async def verify_otp(self, *, otp_id: str, code: str) -> str | None: ...
    async def check_step_up(self, token: str, *, purpose: str, bind_hash: str | None) -> bool: ...
    # comms: in-app notices and messages to contacts that may have no account
    async def notify(self, notification: Notification) -> str: ...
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
    ) -> str: ...
    # tamper-evident audit trail of the organisation (Core's hash chain)
    async def record_audit(self, events: list[dict[str, Any]]) -> None: ...
    # files and documents
    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload: ...
    async def store_file(
        self,
        *,
        filename: str,
        content_type: str,
        data: bytes,
        purpose: str,
        org_id: str | None,
    ) -> StoredFile: ...
    async def fetch_file(self, file_id: str) -> bytes: ...
    async def delete_file(self, file_id: str) -> None: ...
    async def parse_document(self, *, file_id: str, kind: str, retain: bool = True) -> ParsedDocument: ...
    async def render_document(self, *, title: str, html: str, org_id: str | None, idempotency_key: str) -> Rendered: ...
    # consent
    async def create_grant(
        self, *, user_id: str, org_id: str | None, purpose: str, resource: str, scope: list[str], idempotency_key: str
    ) -> str: ...
    async def revoke_grant(self, grant_id: str) -> None: ...
    async def report_dsr_result(
        self, *, dsr_id: str, status: str, summary: dict[str, Any], export_file_id: str | None = None
    ) -> None: ...
    # billing
    async def entitlements(self, org_id: str) -> Entitlements: ...
    async def report_usage(self, *, org_id: str, unit: str, quantity: int, idempotency_key: str) -> None: ...
    # agents
    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        run_id: str | None,
        arguments: dict[str, Any],
    ) -> PolicyDecision: ...
    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        summary: str,
        payload: dict[str, Any],
        org_id: str | None,
    ) -> str: ...
    async def decide_approval(self, *, approval_id: str, decision: str, note: str | None = None) -> None: ...
    # ai: a registered prompt run by Core; None when no model answers (callers fall back)
    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> None: ...
    async def run_prompt(
        self, *, prompt_id: str, payload: dict[str, Any], org_id: str | None, locale: str = "fa"
    ) -> dict[str, Any] | None: ...
    # reference data and customer webhooks
    async def holidays(self, *, year: int) -> list[date]: ...
    async def webhooks(self, org_id: str) -> list[dict[str, Any]]: ...
    async def create_webhook(self, *, org_id: str, url: str, events: list[str]) -> dict[str, Any]: ...
    async def delete_webhook(self, *, org_id: str, webhook_id: str) -> None: ...
    async def test_webhook(self, *, org_id: str, webhook_id: str) -> dict[str, Any]: ...
    async def aclose(self) -> None: ...


def get_platform(request: Request) -> Platform:
    platform: Platform = request.app.state.platform
    return platform


__all__ = ["Platform", "get_platform"]
