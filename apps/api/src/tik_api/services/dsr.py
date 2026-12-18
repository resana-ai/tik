"""Data subject requests from Core ``consent``: export everything, or delete within the rules of
the retention table (spec §5 "retention", §10)."""

import json
from typing import Any

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.tokens import hash_token, new_token
from tik_api.errors import Problem
from tik_api.models.core import Check, CheckConsent, Claim, Subject, Upload, VerificationRequest
from tik_api.models.outcomes import CandidateNotice, Dispute, Report
from tik_api.models.people import EmploymentConfirmation, Referee
from tik_api.models.platform import UserTombstone
from tik_api.models.wallet import Credential, RequestView, Share, ShareView, UserSettings
from tik_api.platform import Platform
from tik_api.platform.http import valid_identifier
from tik_api.services import consents, request_views, wallet
from tik_api.services.common import audit, contact_hmac, seal, unseal

log = structlog.get_logger()


async def export_for(session: AsyncSession, user_id: str) -> dict[str, Any]:
    views = [
        {"org_id": row.tenant_id, **request_views.unpack(row).model_dump(mode="json", exclude_none=True)}
        for row in await session.scalars(select(RequestView).where(RequestView.user_id == user_id))
    ]
    subject = await session.scalar(select(Subject).where(Subject.user_id == user_id))
    if subject is None:
        return {"user_id": user_id, "subject": None, **({"request_views": views} if views else {})}
    data: dict[str, Any] = {
        "user_id": user_id,
        "subject": {
            "id": subject.id,
            "display_name_fa": subject.display_name_fa,
            "display_name_en": subject.display_name_en,
            "identity_level": subject.identity_level,
            "identity_verified_at": subject.identity_verified_at,
        },
        "requests": [],
        "credentials": [],
        "shares": [],
    }
    if views:
        data["request_views"] = views
    for request in (
        await session.scalars(select(VerificationRequest).where(VerificationRequest.subject_id == subject.id))
    ).all():
        checks = (await session.scalars(select(Check).where(Check.request_id == request.id))).all()
        consent_rows = (await session.scalars(select(CheckConsent).where(CheckConsent.request_id == request.id))).all()
        data["requests"].append(
            {
                "id": request.id,
                "status": request.status,
                "purpose": request.purpose,
                "organization": request.tenant_id if request.tenant_id != "personal" else None,
                "created_at": request.created_at,
                "checks": [
                    {
                        "id": c.id,
                        "type": c.type,
                        "status": c.status,
                        "result": c.result,
                        "assurance_level": c.assurance_level,
                        "source": c.source,
                        "completed_at": c.completed_at,
                    }
                    for c in checks
                ],
                "consents": [
                    {
                        "id": c.id,
                        "granted_at": c.granted_at,
                        "revoked_at": c.revoked_at,
                        "texts": c.consent_text_versions,
                    }
                    for c in consent_rows
                ],
            }
        )
    for credential in (await session.scalars(select(Credential).where(Credential.user_id == user_id))).all():
        item = wallet.view(credential, include_claims=True)
        data["credentials"].append(item)
    for share in (await session.scalars(select(Share).where(Share.user_id == user_id))).all():
        data["shares"].append(
            {
                "id": share.id,
                "created_at": share.created_at,
                "expires_at": share.expires_at,
                "revoked_at": share.revoked_at,
                "view_count": share.view_count,
            }
        )
    settings_row = await session.get(UserSettings, user_id)
    if settings_row:
        data["settings"] = {
            "language": settings_row.language,
            "profile_badges": settings_row.profile_badges,
            "plan": settings_row.plan,
        }
    return data


async def delete_for(session: AsyncSession, platform: Platform, user_id: str) -> dict[str, int]:
    """Erase what the retention table says; keep what a law or an open dispute requires, with the reason."""
    counts = {"credentials": 0, "checks": 0, "consents": 0, "uploads": 0, "kept_for_dispute": 0}
    await request_views.lock_owner(session, user_id)
    await session.execute(delete(RequestView).where(RequestView.user_id == user_id))
    if await session.get(UserTombstone, user_id) is None:  # before anything else: a replay must not rebuild this person
        session.add(UserTombstone(user_id=user_id, erased_at=clock.now()))
        await session.flush()
    subject = await session.scalar(select(Subject).where(Subject.user_id == user_id))
    if subject is None:
        return counts
    now = clock.now()
    for credential in (await session.scalars(select(Credential).where(Credential.user_id == user_id))).all():
        await wallet.revoke_credential(session, credential, "dsr")
        counts["credentials"] += 1
    for share in (await session.scalars(select(Share).where(Share.user_id == user_id))).all():
        if share.revoked_at is None:
            share.revoked_at, share.revoke_reason = now, "dsr"
        await session.execute(delete(ShareView).where(ShareView.share_id == share.id))
    open_disputes = {
        d.check_id
        for d in (
            await session.scalars(
                select(Dispute).where(Dispute.subject_id == subject.id, Dispute.status.in_(("open", "under_review")))
            )
        ).all()
    }
    for consent in (await session.scalars(select(CheckConsent).where(CheckConsent.subject_id == subject.id))).all():
        await consents.apply_revocation(session, platform, consent, by="dsr")
        counts["consents"] += 1  # the snapshot (text version, time, revocation) stays as proof of consent
    for check in (await session.scalars(select(Check).where(Check.subject_id == subject.id).with_for_update())).all():
        if check.id in open_disputes:
            counts["kept_for_dispute"] += 1  # kept with the reason: an open dispute (spec §5)
            continue
        await session.execute(delete(Claim).where(Claim.check_id == check.id))
        check.result = check.assurance_level = check.source = check.explanation = check.reason_code = None
        check.params, check.evidence_refs = {}, []  # only the type, the date and the price remain, for invoices
        counts["checks"] += 1
    for request in (
        await session.scalars(select(VerificationRequest).where(VerificationRequest.subject_id == subject.id))
    ).all():
        await session.execute(delete(Report).where(Report.request_id == request.id))
        await session.execute(delete(CandidateNotice).where(CandidateNotice.request_id == request.id))
        request.candidate_name, request.candidate_contact_enc = None, None
    for referee in (
        await session.scalars(
            select(Referee).where(
                Referee.request_id.in_(
                    select(VerificationRequest.id).where(VerificationRequest.subject_id == subject.id)
                )
            )
        )
    ).all():
        referee.contact_enc, referee.draft_enc = None, None
    for upload in (
        await session.scalars(select(Upload).where(Upload.user_id == user_id, Upload.deleted_at.is_(None)))
    ).all():
        try:
            await platform.delete_file(upload.id)
        except Problem:
            log.warning("upload_delete_deferred", file_id=upload.id)
            continue
        upload.deleted_at = now
        counts["uploads"] += 1
    settings_row = await session.get(UserSettings, user_id)
    if settings_row:
        await session.delete(settings_row)
    if not open_disputes:
        subject.display_name_fa = subject.display_name_en = subject.national_id_hmac = subject.mobile_hmac = None
        subject.identity_level = "deleted"
    audit(session, tenant_id="personal", actor="system", action="dsr.delete", target=subject.id, details=counts)
    return counts


async def erase_contacts(session: AsyncSession, subject: dict[str, Any]) -> dict[str, int]:
    """A referee, an HR contact or a candidate who never had an account is found by the keyed hash of the address
    Core names (``subject.emails`` and ``subject.phones``). What they wrote and where we reach them is erased; the
    candidate's own record keeps only that this referee did not answer."""
    hashes = {
        h for raw in [*(subject.get("emails") or []), *(subject.get("phones") or [])] if (h := contact_hmac(str(raw)))
    }
    counts = {"referees": 0, "hr_contacts": 0, "invites": 0}
    if not hashes:
        return counts
    now = clock.now()
    for referee in (await session.scalars(select(Referee).where(Referee.contact_hmac.in_(hashes)))).all():
        referee.contact_enc = referee.draft_enc = referee.token_hash = None
        referee.name_enc = seal(referee.tenant_id, "")
        if referee.status in {"invited", "opened", "consented"}:
            referee.status = "declined"
            referee.declined_at = now
        from tik_api.models.people import ReferenceResponse

        await session.execute(delete(ReferenceResponse).where(ReferenceResponse.reference_id == referee.id))
        counts["referees"] += 1
    for row in (
        await session.scalars(select(EmploymentConfirmation).where(EmploymentConfirmation.contact_hmac.in_(hashes)))
    ).all():
        row.contact_enc, row.confirmed_title_enc = "", None
        row.token_hash = hash_token(new_token())  # the column is unique and not null: the old link no longer matches
        if row.status in {"sent", "opened"}:
            row.status = "expired"
        counts["hr_contacts"] += 1
    return counts


async def handle_request(session: AsyncSession, platform: Platform, data: dict[str, Any]) -> None:
    """``core.dsr.requested``: act and report the result to Core (``POST /dsr/{id}/result``)."""
    products = data.get("products", ["tik"])
    if not valid_identifier(data.get("dsr_id")) or not isinstance(products, list) or "tik" not in products:
        return
    dsr_id = str(data["dsr_id"])
    who = data.get("subject") or {}
    user_id = who.get("user_id")
    kind = data.get("kind")
    contacts = await erase_contacts(session, who) if kind == "delete" else {}
    if not user_id:  # a person without an account here: only the contacts they gave, if any
        await platform.report_dsr_result(
            dsr_id=dsr_id, status="completed", summary={"records": sum(contacts.values()), **contacts}
        )
        return
    if kind == "delete":
        counts = await delete_for(session, platform, str(user_id))
        await platform.report_dsr_result(dsr_id=dsr_id, status="completed", summary={**counts, **contacts})
        return
    export = await export_for(session, str(user_id))
    file_id: str | None = None
    try:
        stored = await platform.store_file(
            filename=f"tik-export-{dsr_id}.json",
            content_type="text/plain",
            data=json.dumps(export, ensure_ascii=False, default=str).encode(),
            purpose="tik.dsr_export",
            org_id=None,
        )
        file_id = stored.file_id
    except Problem:
        log.warning("dsr_export_not_stored", dsr_id=dsr_id)
    await platform.report_dsr_result(
        dsr_id=dsr_id,
        status="completed",
        summary={"requests": len(export.get("requests", [])), "credentials": len(export.get("credentials", []))},
        export_file_id=file_id,
    )


_ = (seal, unseal)
