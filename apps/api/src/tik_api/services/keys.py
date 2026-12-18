"""Issuer key incidents: revoke everything signed with a key and issue it again under the new one
(spec §4 "key rotation", the runbook for a leaked key). Needs the new key already configured."""

import json
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.models.core import Subject
from tik_api.models.wallet import Credential, IssuerKey
from tik_api.services import issuer, wallet
from tik_api.services.common import audit, unseal
from tik_api.settings import Settings

log = structlog.get_logger()


async def compromise_key(session: AsyncSession, settings: Settings, kid: str, actor: str) -> dict[str, Any]:
    """Mark the key compromised, revoke each credential signed with it (its status bit is set at once)
    and issue the same claims again with the active key. Shares of the old credentials end; people
    are told in the wallet."""
    active = await issuer.ensure_issuer_state(session, settings)
    if active.kid == kid:
        raise ValueError(
            "configure the replacement key (TIK_ISSUER_KEY_PEM and TIK_ISSUER_KID) before revoking the active one"
        )
    key = await session.get(IssuerKey, kid)
    if key is None:
        raise LookupError(kid)
    key.status, key.rotated_at = "compromised", clock.now()
    revoked = reissued = 0
    for old in (
        await session.scalars(
            select(Credential).where(Credential.kid == kid, Credential.status != "revoked").with_for_update()
        )
    ).all():
        claims = json.loads(unseal("personal", old.claims_enc))
        subject = await session.get(Subject, old.subject_id)
        meta = (
            old.type,
            old.title,
            old.expires_at,
            old.assurance_level,
            old.environment,
            old.source_check_id,
            old.visibility,
        )
        await wallet.revoke_credential(
            session, old, "key_compromise"
        )  # the claims were read above, before they are cleared
        revoked += 1
        if subject is None or not claims:
            continue
        await wallet.mint(
            session,
            settings,
            subject=subject,
            ctype=meta[0],
            claims=claims,
            title=meta[1],
            expires=meta[2],
            assurance=meta[3],
            environment=meta[4],
            method=None,
            source="reissue",
            verified_at=None,
            source_check_id=meta[5],
            visibility=meta[6],
        )
        reissued += 1
    audit(
        session,
        tenant_id=None,
        actor=actor,
        action="issuer.key_compromised",
        target=kid,
        details={"revoked": revoked, "reissued": reissued},
    )
    return {"kid": kid, "revoked": revoked, "reissued": reissued}
