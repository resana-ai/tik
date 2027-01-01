"""The wallet: my credentials, their details, visibility on the Core profile, export and deletion."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import or_, select

from tik_api import clock
from tik_api.deps import PersonalDB, PlatformDep, SystemDB
from tik_api.domain import disclosure
from tik_api.errors import Problem, problem_responses
from tik_api.events import outbox  # noqa: F401
from tik_api.models.core import Check, Subject
from tik_api.models.wallet import Credential, Share
from tik_api.pagination import Cursor, Limit, Page, paginate
from tik_api.schemas.wallet import CredentialPatch
from tik_api.security import Principal, require_person
from tik_api.services import dsr, shares, stepup, wallet
from tik_api.services.common import emit, get_or_404
from tik_api.settings import get_settings
from tik_common.vc import integrity

router = APIRouter(tags=["wallet"])
Read = Annotated[Principal, Depends(require_person("tik.credentials:read"))]
Write = Annotated[Principal, Depends(require_person("tik.credentials:write"))]


async def _own(session: PersonalDB, principal: Principal, credential_id: str) -> Credential:
    credential = await get_or_404(session, Credential, credential_id)
    if credential.user_id != principal.sub:
        raise Problem(404, "not-found", "Not found")
    return credential


@router.get("/me/credentials", summary="My wallet")
async def list_credentials(
    principal: Read,
    session: PersonalDB,
    include_expired: bool = False,
    type: Annotated[str | None, Query()] = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Page[dict[str, Any]]:
    now = clock.now()
    stmt = select(Credential).where(Credential.user_id == principal.sub)
    if type:
        stmt = stmt.where(Credential.type == type)
    if not include_expired:
        # Match credential_state before taking the page. Suspension takes precedence over expiry.
        stmt = stmt.where(
            Credential.status != "revoked",
            or_(Credential.status == "suspended", Credential.expires_at.is_(None), Credential.expires_at > now),
        )
    rows, next_cursor = await paginate(
        session, stmt, created_at=Credential.created_at, id_=Credential.id, limit=limit, cursor=cursor
    )
    return Page(items=[wallet.view(c, now=now) for c in rows], next_cursor=next_cursor)


@router.get("/me/credentials/{credential_id}", summary="Details: claims, source check and the shares that depend on it")
async def get_credential(credential_id: str, principal: Read, session: PersonalDB) -> dict[str, Any]:
    credential = await _own(session, principal, credential_id)
    out = wallet.view(credential, include_claims=True)
    dependent = (
        await session.scalars(
            select(Share).where(Share.user_id == principal.sub, Share.credential_ids.contains([credential.id]))
        )
    ).all()
    out["shares"] = [
        {"id": s.id, "status": shares.share_state(s), "expires_at": s.expires_at, "view_count": s.view_count}
        for s in dependent
    ]
    out["never_disclosable"] = sorted(disclosure.NEVER_DISCLOSABLE)
    return out


@router.patch("/me/credentials/{credential_id}", summary="Show or hide this credential's tick on my Resana profile")
async def patch_credential(
    credential_id: str, body: CredentialPatch, principal: Write, session: PersonalDB
) -> dict[str, Any]:
    credential = await _own(session, principal, credential_id)
    if credential.status == "revoked":
        raise Problem(410, "share-unavailable", "This credential was revoked")
    if credential.environment == "sandbox" and body.visibility:
        raise Problem(422, "test-data-not-allowed", "Test data never enters a real profile")
    credential.visibility = body.visibility
    settings_row = await shares.user_settings(session, principal.sub)
    settings_row.profile_badges = {**settings_row.profile_badges, credential.id: body.visibility}
    emit(  # Core ``profiles`` shows or removes the tick from this event
        session,
        "tik.credential.issued",
        principal.sub,
        {
            "credential_id": credential.id,
            "user_id": principal.sub,
            "type": credential.type,
            "assurance_level": credential.assurance_level,
            "visibility": credential.visibility,
            "expires_at": credential.expires_at.isoformat() if credential.expires_at else None,
        },
        None,
    )
    return wallet.view(credential)


@router.delete(
    "/me/credentials/{credential_id}",
    status_code=204,
    summary="Delete a credential: it is revoked in the status list and its shares end",
)
async def delete_credential(credential_id: str, principal: Write, session: PersonalDB) -> Response:
    credential = await _own(session, principal, credential_id)
    await wallet.revoke_credential(session, credential, "user")
    return Response(status_code=204)


@router.get(
    "/me/credentials/{credential_id}/export",
    summary="Download the credential for an outside wallet (needs a one-time code)",
    responses=problem_responses(401),
)
async def export_credential(
    credential_id: str,
    principal: Write,
    session: PersonalDB,
    platform: PlatformDep,
    format: Annotated[str, Query(pattern="^(sd_jwt|ldp_vc)$")] = "sd_jwt",
) -> Response:
    credential = await _own(session, principal, credential_id)
    if wallet.credential_state(credential) == "revoked":
        raise Problem(410, "share-unavailable", "This credential was revoked")
    await stepup.require(platform, principal, purpose="export", bound_to=stepup.binding("export", credential.id))
    issued = await wallet.load_disclosures(credential)
    if format == "sd_jwt":
        return Response(
            issued.compact(),
            media_type="application/dc+sd-jwt",
            headers={
                "Content-Disposition": f'attachment; filename="{credential.id}.sd-jwt"',
                "Cache-Control": "private, no-store",
            },
        )
    from tik_api.services import issuer

    settings = get_settings()
    iss = await issuer.ensure_issuer_state(session, settings)
    claims = wallet.claims_of(credential)
    document: dict[str, Any] = {
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "id": f"urn:tik:credential:{credential.id}",
        "type": [
            "VerifiableCredential",
            {
                "identity": "TikIdentityCredential",
                "degree": "TikDegreeCredential",
                "employment": "TikEmploymentCredential",
                "certificate": "TikCertificateCredential",
                "reference_summary": "TikReferenceSummaryCredential",
            }[credential.type],
        ],
        "issuer": iss.did,
        "validFrom": credential.issued_at.isoformat().replace("+00:00", "Z"),
        "credentialSubject": {
            "id": f"urn:tik:holder:{credential.id}",
            **claims,
            "assuranceLevel": credential.assurance_level,
            "environment": credential.environment,
        },
        "credentialStatus": [
            {
                "id": f"{issuer.status_list_url(settings, credential.status_list_id)}#{credential.status_list_index}",
                "type": "BitstringStatusListEntry",
                "statusPurpose": "revocation",
                "statusListIndex": str(credential.status_list_index),
                "statusListCredential": issuer.status_list_url(settings, credential.status_list_id),
            },
            *(
                [
                    {
                        "id": f"{issuer.status_list_url(settings, credential.suspension_list_id)}#{credential.suspension_index}",
                        "type": "BitstringStatusListEntry",
                        "statusPurpose": "suspension",
                        "statusListIndex": str(credential.suspension_index),
                        "statusListCredential": issuer.status_list_url(settings, credential.suspension_list_id),
                    }
                ]
                if credential.suspension_list_id
                else []
            ),
        ],
    }
    if credential.expires_at:
        document["validUntil"] = credential.expires_at.isoformat().replace("+00:00", "Z")
    secured = integrity.secure(
        document, iss.key, verification_method=f"{iss.did}#{credential.kid}", created=clock.now()
    )
    return Response(
        json.dumps(secured, ensure_ascii=False),
        media_type="application/vc+ld+json",
        headers={
            "Content-Disposition": f'attachment; filename="{credential.id}.vc.json"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/me/credentials/{credential_id}/renew", summary="Verify again before it expires")
async def renew_credential(credential_id: str, principal: Write, session: PersonalDB) -> dict[str, Any]:
    credential = await _own(session, principal, credential_id)
    return {
        "credential_id": credential.id,
        "action": "start_check",
        "type": {"reference_summary": "reference"}.get(credential.type, credential.type),
        "path": f"/wallet/verify/{'identity' if credential.type == 'identity' else credential.type}",
    }


@router.get("/me/export", summary="Everything Tik holds about me, as JSON")
async def export_me(principal: Read, session: SystemDB) -> dict[str, Any]:
    return await dsr.export_for(session, principal.sub)


@router.get("/me/profile-state", summary="Subject and identity level", include_in_schema=True)
async def profile_state(principal: Read, session: PersonalDB) -> dict[str, Any]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    return {
        "identity_level": subject.identity_level if subject else "none",
        "display_name_fa": subject.display_name_fa if subject else None,
        "display_name_en": subject.display_name_en if subject else None,
        "verified_at": subject.identity_verified_at if subject else None,
    }


_ = (Request, Check)
