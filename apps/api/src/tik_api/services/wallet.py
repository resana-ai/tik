"""The wallet: issuing credentials from verified checks, revoking them, selective sharing.

A credential is an SD-JWT VC signed by the issuer (``did:web``), with every claim hidden behind a
salted digest. The signed JWT and the disclosures are kept (encrypted); a share reveals only the
disclosures the person chose. Revoking sets a bit in a published Bitstring Status List.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import disclosure, rules
from tik_api.ids import new_id
from tik_api.models.core import PERSONAL, Check, Claim, Subject
from tik_api.models.people import ReferenceSummary
from tik_api.models.wallet import Credential, Share
from tik_api.services import issuer
from tik_api.services.common import audit, emit, seal, unseal
from tik_api.settings import Settings, get_settings
from tik_common.vc import sdjwt, statuslist

log = structlog.get_logger()


def _epoch(moment: datetime) -> int:
    return int(moment.timestamp())


async def check_claims(session: AsyncSession, check: Check) -> dict[str, str]:
    """The verified values of a check (the claimed one where a person confirmed it as it was)."""
    values: dict[str, str] = {}
    for claim in (await session.scalars(select(Claim).where(Claim.check_id == check.id))).all():
        token = claim.verified_value_enc or claim.claimed_value_enc
        if token:
            values[claim.field] = unseal(check.tenant_id, token)
    return values


def credential_type_of(check: Check) -> str | None:
    from tik_api.domain.checktypes import spec_of

    return spec_of(check.type).credential_type


def _period(period: str | None) -> tuple[str | None, str | None]:
    if not period or ".." not in period:
        return period, None
    start, _, end = period.partition("..")
    return start or None, end or None


async def build_claims(
    session: AsyncSession, check: Check, subject: Subject
) -> tuple[str, dict[str, Any], str, datetime | None] | None:
    """``(type, claims, title, certificate_expiry)`` for a verified check, or ``None``."""
    ctype = credential_type_of(check)
    if ctype is None:
        return None
    values = await check_claims(session, check)
    if ctype == "identity":
        name_fa = subject.display_name_fa or values.get("name_fa")
        if not name_fa:
            return None
        name_en = subject.display_name_en or values.get("name_en")
        claims = {"name_fa": name_fa, "name_en": name_en or "", "national_id_verified": True, "nationality": "IR"}
        return ctype, claims, f"هویت تأییدشده — {name_fa}", None
    if ctype == "degree":
        claims = {
            k: values[k]
            for k in ("institution", "degree", "field", "graduation_year", "degree_number")
            if values.get(k)
        }
        if not claims.get("institution"):
            return None
        return (
            ctype,
            claims,
            f"{claims.get('degree', '')} {claims.get('field', '')} — {claims['institution']}".strip(),
            None,
        )
    if ctype == "employment":
        start, end = _period(values.get("period"))
        current = values.get("current") == "true"
        claims = {
            "employer": values.get("employer", ""),
            "title": values.get("title", ""),
            "period_from": start,
            "period_to": None if current else end,
            "employment_type": values.get("employment_type") or "employee",
            "current": current,
        }
        if not claims["employer"]:
            return None
        return (
            ctype,
            {k: v for k, v in claims.items() if v is not None},
            f"{claims['title']} — {claims['employer']}",
            None,
        )
    if ctype == "certificate":
        claims = {k: values[k] for k in ("name", "issuer", "issued_on", "expires_on") if values.get(k)}
        if not claims.get("name"):
            return None
        expires = None
        if claims.get("expires_on"):
            try:
                expires = datetime.fromisoformat(str(claims["expires_on"])).replace(tzinfo=UTC)
            except ValueError:
                expires = None
        return ctype, claims, f"{claims['name']} — {claims.get('issuer', '')}".strip(" —"), expires
    if ctype == "reference_summary":
        summary = await session.scalar(
            select(ReferenceSummary)
            .where(ReferenceSummary.check_id == check.id, ReferenceSummary.status == "ready")
            .order_by(ReferenceSummary.version.desc())
            .limit(1)
        )
        if summary is None:
            return None
        points = [str(p.get("text", "")) for p in summary.points if p.get("shareable", True)]
        if not points:
            return None
        return (
            ctype,
            {"points": points, "completed_count": summary.completed_count, "total_count": summary.total_count},
            "خلاصه‌ی معرف‌ها",
            None,
        )
    return None


async def issue_from_check(
    session: AsyncSession, check: Check, *, visibility: bool = False, settings: Settings | None = None
) -> Credential | None:
    """Issue the credential a verified check earns (spec §3 "issuing"); one credential per check."""
    settings = settings or get_settings()
    if check.result != "verified" or check.status not in {"completed", "disputed"} or not check.subject_id:
        return None
    existing = await session.scalar(
        select(Credential).where(Credential.source_check_id == check.id, Credential.status != "revoked")
    )
    if existing is not None:
        return existing
    subject = await session.get(Subject, check.subject_id)
    if subject is None:
        return None
    built = await build_claims(session, check, subject)
    if built is None:
        return None
    ctype, claims, title, cert_expiry = built
    expires = rules.credential_expiry(
        ctype, issued_at=clock.now(), current_employment=bool(claims.get("current")), certificate_expires=cert_expiry
    )
    credential = await mint(
        session,
        settings,
        subject=subject,
        ctype=ctype,
        claims=claims,
        title=title,
        expires=expires,
        assurance=check.assurance_level or "self_declared",
        environment=check.environment,
        method=check.method,
        source=check.source,
        verified_at=check.completed_at,
        source_check_id=check.id,
        visibility=visibility,
    )
    return credential


async def mint(
    session: AsyncSession,
    settings: Settings,
    *,
    subject: Subject,
    ctype: str,
    claims: dict[str, Any],
    title: str,
    expires: datetime | None,
    assurance: str,
    environment: str,
    method: str | None,
    source: str | None,
    verified_at: datetime | None,
    source_check_id: str | None,
    visibility: bool = False,
) -> Credential:
    """Sign a credential for the claims, with a random slot in each status list, and queue its event."""
    schema = disclosure.SCHEMAS[ctype]
    now = clock.now()
    iss = await issuer.ensure_issuer_state(session, settings)
    revocation, r_index = await issuer.allocate_slot(session, "revocation")
    suspension, s_index = await issuer.allocate_slot(session, "suspension")
    credential_id = new_id("vc")
    visible: dict[str, Any] = {
        "iss": iss.did,
        "sub": credential_id,
        "vct": schema.vct,
        "iat": _epoch(now),
        "nbf": _epoch(now),
        "assurance_level": assurance,
        "verified_at": (verified_at or now).isoformat(),
        "verification_method": method,
        "source": source,
        "env": environment,
        "status": statuslist.token_status_claim(issuer.status_list_url(settings, revocation.id), r_index),
        "status_suspension": statuslist.token_status_claim(issuer.status_list_url(settings, suspension.id), s_index),
    }
    if expires is not None:
        visible["exp"] = _epoch(expires)
    issued = sdjwt.issue(
        key=iss.key, kid=iss.kid, claims=visible, disclosable={k: v for k, v in claims.items() if k in schema.fields}
    )
    credential = Credential(
        id=credential_id,
        tenant_id=PERSONAL,
        subject_id=subject.id,
        user_id=subject.user_id,
        type=ctype,
        format="sd_jwt_vc",
        title=title[:200],
        claims_digest=sdjwt.digest(json.dumps(claims, sort_keys=True, ensure_ascii=False)),
        claims_enc=seal(PERSONAL, json.dumps(claims, ensure_ascii=False)),
        issued_jwt=issued.jwt,
        disclosures_enc=seal(
            PERSONAL, json.dumps({"names": list(issued.names), "disclosures": list(issued.disclosures)})
        ),
        kid=iss.kid,
        assurance_level=assurance,
        environment=environment,
        status_list_id=revocation.id,
        status_list_index=r_index,
        suspension_list_id=suspension.id,
        suspension_index=s_index,
        source_check_id=source_check_id,
        issued_at=now,
        expires_at=expires,
        visibility=visibility,
        status="active",
    )
    session.add(credential)
    await session.flush()
    emit(
        session,
        "tik.credential.issued",
        subject.user_id,
        {
            "credential_id": credential.id,
            "user_id": subject.user_id,
            "type": ctype,
            "assurance_level": credential.assurance_level,
            "visibility": visibility,
            "expires_at": expires.isoformat() if expires else None,
        },
        None,
    )
    audit(
        session,
        tenant_id=PERSONAL,
        actor="system",
        action="credential.issue",
        target=credential.id,
        details={"type": ctype},
    )
    return credential


def credential_state(credential: Credential, now: datetime | None = None) -> str:
    if credential.status in {"revoked", "suspended"}:
        return credential.status
    if credential.expires_at and credential.expires_at <= (now or clock.now()):
        return "expired"
    return "active"


async def revoke_credential(session: AsyncSession, credential: Credential, reason: str) -> None:
    """Revoke (user delete, DSR, withdrawn consent, key incident): flip the bit, end the shares that
    carry it, drop the claim values; only the status slot stays (spec §5 "retention")."""
    if credential.status == "revoked":
        return
    now = clock.now()
    await issuer.set_status_bit(session, credential.status_list_id, credential.status_list_index, True)
    credential.status, credential.revoked_at, credential.revoke_reason = "revoked", now, reason
    credential.claims_enc = seal(PERSONAL, "{}")
    credential.disclosures_enc = seal(PERSONAL, '{"names": [], "disclosures": []}')
    credential.issued_jwt, credential.visibility = "", False
    for share in (
        await session.scalars(
            select(Share).where(Share.credential_ids.contains([credential.id]), Share.revoked_at.is_(None))
        )
    ).all():
        share.revoked_at, share.revoke_reason = now, "credential_revoked"
    emit(
        session,
        "tik.credential.revoked",
        credential.user_id,
        {"credential_id": credential.id, "user_id": credential.user_id, "revoked_at": now.isoformat()},
        None,
    )
    audit(
        session,
        tenant_id=PERSONAL,
        actor="system",
        action="credential.revoke",
        target=credential.id,
        details={"reason": reason},
    )


async def suspend_credential(session: AsyncSession, credential: Credential) -> None:
    if credential.status != "active" or not credential.suspension_list_id or credential.suspension_index is None:
        return
    await issuer.set_status_bit(session, credential.suspension_list_id, credential.suspension_index, True)
    credential.status = "suspended"


async def resume_credential(session: AsyncSession, credential: Credential) -> None:
    if credential.status != "suspended" or not credential.suspension_list_id or credential.suspension_index is None:
        return
    await issuer.set_status_bit(session, credential.suspension_list_id, credential.suspension_index, False)
    credential.status = "active"


async def load_disclosures(credential: Credential) -> sdjwt.Issued:
    data = json.loads(unseal(PERSONAL, credential.disclosures_enc))
    return sdjwt.Issued(credential.issued_jwt, tuple(data["disclosures"]), tuple(data["names"]))


def claims_of(credential: Credential) -> dict[str, Any]:
    return dict(json.loads(unseal(PERSONAL, credential.claims_enc)))


def view(credential: Credential, *, include_claims: bool = False, now: datetime | None = None) -> dict[str, Any]:
    state = credential_state(credential, now)
    out: dict[str, Any] = {
        "credential_id": credential.id,
        "id": credential.id,
        "type": credential.type,
        "title": credential.title,
        "assurance_level": credential.assurance_level,
        "issued_at": credential.issued_at,
        "expires_at": credential.expires_at,
        "status": state,
        "visibility": credential.visibility,
        "environment": credential.environment,
        "format": credential.format,
        "source_check_id": credential.source_check_id,
        "fields": list(disclosure.SCHEMAS[credential.type].fields),
    }
    if include_claims and state != "revoked":
        out["claims"] = claims_of(credential)
    return out


async def active_shares_count(session: AsyncSession, user_id: str) -> int:
    now = clock.now()
    return int(
        await session.scalar(
            select(func.count())
            .select_from(Share)
            .where(
                Share.user_id == user_id, Share.revoked_at.is_(None), Share.expires_at > now, Share.state == "active"
            )
        )
        or 0
    )


def expiry_options(plan: str) -> tuple[int, ...]:
    return (7, 30, 90, 365) if plan == "plus" else (7, 30, 90)


_ = timedelta
