"""The credential issuer: its signing key, its ``did:web`` document and the published status lists.

The private key comes from configuration (``TIK_ISSUER_KEY_PEM``; Vault through an ExternalSecret in
staging and prod) and is never stored in the database or written to a log. Rotation adds a new key
with a new ``kid``; older keys stay in the DID document for verification only.
"""

import base64
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import structlog
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.ids import new_id
from tik_api.models.wallet import IssuerKey, StatusList
from tik_api.settings import Settings, get_settings
from tik_common.vc import did, integrity, jose, statuslist

log = structlog.get_logger()
_ephemeral: dict[str, ec.EllipticCurvePrivateKey] = {}


@dataclass(frozen=True, slots=True)
class Issuer:
    did: str
    kid: str
    key: ec.EllipticCurvePrivateKey

    @property
    def verification_method(self) -> str:
        return f"{self.did}#{self.kid}"


def load_issuer(settings: Settings | None = None) -> Issuer:
    settings = settings or get_settings()
    pem = settings.issuer_key_pem.get_secret_value().replace("\\n", "\n")  # an env file holds the PEM on one line
    if pem:
        pem = pem.strip()
        try:
            if not pem.startswith("-----BEGIN "):
                pem = base64.b64decode(pem, validate=True).decode("ascii")
            key = jose.load_private_key(pem)
        except TypeError, ValueError:
            raise RuntimeError("TIK_ISSUER_KEY_PEM must be a P-256 private PEM or its base64 encoding") from None
    elif settings.env in {"dev", "test"}:
        key = _ephemeral.setdefault(settings.issuer_kid, jose.load_private_key(jose.generate_private_pem()))
        log.warning("issuer_key_ephemeral", kid=settings.issuer_kid)  # credentials die with the process
    else:  # pragma: no cover - settings validation refuses this first
        raise RuntimeError("TIK_ISSUER_KEY_PEM is required")
    return Issuer(settings.issuer_did, settings.issuer_kid, key)


def status_list_url(settings: Settings, list_id: str) -> str:
    return f"{str(settings.credentials_base_url).rstrip('/')}/v1/status-lists/{list_id}"


async def ensure_issuer_state(session: AsyncSession, settings: Settings | None = None) -> Issuer:
    """Record the active key's public part and make sure both status lists exist."""
    settings = settings or get_settings()
    issuer = load_issuer(settings)
    now = clock.now()
    keys = list((await session.scalars(select(IssuerKey))).all())
    active = next((k for k in keys if k.kid == issuer.kid), None)
    if active is None:
        session.add(
            IssuerKey(
                kid=issuer.kid, status="active", public_jwk=jose.public_jwk(issuer.key, issuer.kid), created_at=now
            )
        )
    elif active.status != "active" and active.status != "compromised":
        active.status = "active"
    for key in keys:
        if key.kid != issuer.kid and key.status == "active":
            key.status, key.rotated_at = "retired", now  # a rotation: the old key only verifies
    for purpose in ("revocation", "suspension"):
        exists = await session.scalar(select(StatusList.id).where(StatusList.purpose == purpose).limit(1))
        if exists is None:
            session.add(new_status_list(purpose))
    await session.flush()
    return issuer


def new_status_list(purpose: str) -> StatusList:
    size = statuslist.MIN_SIZE
    return StatusList(
        id=new_id("sl"), purpose=purpose, size=size, bits=bytes(size // 8), version=1, allocated=0, dirty=True
    )


async def allocate_slot(session: AsyncSession, purpose: str) -> tuple[StatusList, int]:
    """A random free index in a list with room; a new list starts when the last is half full."""
    lists = list(
        (
            await session.scalars(
                select(StatusList)
                .where(StatusList.purpose == purpose)
                .order_by(StatusList.created_at.desc())
                .with_for_update()
            )
        ).all()
    )
    current = next((s for s in lists if s.allocated < s.size // 2), None)
    if current is None:
        current = new_status_list(purpose)
        session.add(current)
        await session.flush()
    from tik_api.models.wallet import Credential

    column = Credential.status_list_id if purpose == "revocation" else Credential.suspension_list_id
    index_col = Credential.status_list_index if purpose == "revocation" else Credential.suspension_index
    taken = set((await session.scalars(select(index_col).where(column == current.id))).all())
    slot = statuslist.StatusList(current.size, bytearray(current.bits)).random_free_index(
        {i for i in taken if i is not None}
    )
    current.allocated += 1
    return current, slot


async def set_status_bit(session: AsyncSession, list_id: str, index: int, value: bool = True) -> None:
    row = await session.get(StatusList, list_id, with_for_update=True)
    if row is None:
        return
    bits = statuslist.StatusList(row.size, bytearray(row.bits))
    if bits.get(index) == value:
        return
    bits.set(index, value)
    row.bits, row.version, row.dirty = bytes(bits.bits), row.version + 1, True


async def published_status_list(
    session: AsyncSession, settings: Settings, list_id: str
) -> tuple[StatusList, dict[str, Any]] | None:
    """The signed BitstringStatusListCredential of a list (signed on read; a CDN caches it)."""
    row = await session.get(StatusList, list_id)
    if row is None:
        return None
    issuer = load_issuer(settings)
    published = row.published_at or clock.now()
    credential = statuslist.status_list_credential(
        issuer=issuer.did,
        list_url=status_list_url(settings, row.id),
        purpose=row.purpose,
        status_list=statuslist.StatusList(row.size, bytearray(row.bits)),
        valid_from=published,
    )
    secured = integrity.secure(
        credential, issuer.key, verification_method=issuer.verification_method, created=published
    )
    return row, secured


async def status_list_token(session: AsyncSession, settings: Settings, list_id: str) -> str | None:
    """The same list as an IETF Token Status List (``application/statuslist+jwt``)."""
    row = await session.get(StatusList, list_id)
    if row is None:
        return None
    issuer = load_issuer(settings)
    bits = statuslist.StatusList(row.size, bytearray(row.bits))
    now = int((row.published_at or clock.now()).timestamp())
    payload = {
        "iss": issuer.did,
        "sub": status_list_url(settings, row.id),
        "iat": now,
        "exp": now + 3600,
        "ttl": 300,
        "status_list": {"bits": 1, "lst": bits.encode_token_list()},
    }
    return jose.jws_sign(payload, {"typ": "statuslist+jwt", "kid": issuer.kid}, issuer.key)


async def did_document(session: AsyncSession, settings: Settings) -> dict[str, Any]:
    keys = list((await session.scalars(select(IssuerKey).order_by(IssuerKey.created_at))).all())
    entries = [
        {"jwk": k.public_jwk, "status": k.status, "revoked_at": k.rotated_at if k.status == "compromised" else None}
        for k in keys
    ]
    return did.did_document(settings.issuer_did, entries)


async def trusted_keys(session: AsyncSession) -> dict[str, ec.EllipticCurvePublicKey]:
    """Every key this issuer ever published (a compromised key is trusted for nothing issued after
    the incident: those credentials are revoked in bulk)."""
    keys = list((await session.scalars(select(IssuerKey))).all())
    return {k.kid: jose.public_key_from_jwk(k.public_jwk) for k in keys}


def key_id_for_year(now: datetime) -> str:
    return f"{now.year}-{secrets.token_hex(2)}"
