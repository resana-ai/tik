"""Public verification: any verifier can check a credential, its status list and the issuer."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request, Response
from sqlalchemy import select

from tik_api import clock
from tik_api.deps import SystemDB
from tik_api.errors import Problem, problem_responses
from tik_api.models.wallet import StatusList
from tik_api.ratelimit import check as rate_check
from tik_api.ratelimit import ip_hash
from tik_api.schemas.wallet import VerifyIn
from tik_api.services import issuer
from tik_api.settings import get_settings
from tik_common.vc import integrity, jose, sdjwt, statuslist

router = APIRouter(tags=["verify"])
wellknown = APIRouter(tags=["verify"])


async def _bit(session: SystemDB, uri: str, index: int) -> str:
    """``valid`` / ``set`` for a status list of this issuer, ``unknown`` for anyone else's."""
    list_id = uri.rstrip("/").rsplit("/", 1)[-1]
    row = await session.get(StatusList, list_id)
    if row is None or not uri.startswith(str(get_settings().credentials_base_url)):
        return "unknown"
    return "set" if statuslist.StatusList(row.size, bytearray(row.bits)).get(index) else "valid"


@router.post(
    "/credentials/verify",
    summary="Verify a credential or a presentation: signature, expiry and status are reported apart",
)
async def verify_credential(body: VerifyIn, session: SystemDB, request: Request, response: Response) -> dict[str, Any]:
    await rate_check(request, response, "verify", ip_hash(request))
    if (body.sd_jwt is None) == (body.vc is None):
        raise Problem(422, "validation-error", "Send either sd_jwt or vc")
    keys = await issuer.trusted_keys(session)
    settings = get_settings()
    now = clock.now()
    if body.sd_jwt is not None:
        try:
            checked = sdjwt.verify(
                body.sd_jwt, keys, check_time=False
            )  # expiry is judged below, apart from the signature
        except sdjwt.SdJwtError as exc:
            return {
                "signature": {"valid": False, "reason": str(exc)},
                "issuer": None,
                "expiry": None,
                "status": None,
                "disclosed_claims": {},
            }
        claims = checked.claims
        exp = claims.get("exp")
        expiry = {"valid": not (isinstance(exp, int | float) and exp <= now.timestamp()), "expires_at": exp}
        status: dict[str, str] = {}
        for purpose, claim in (("revocation", "status"), ("suspension", "status_suspension")):
            ref = (claims.get(claim) or {}).get("status_list") if isinstance(claims.get(claim), dict) else None
            status[purpose] = await _bit(session, str(ref["uri"]), int(ref["idx"])) if ref else "unknown"
        hidden = {"_sd", "_sd_alg", "status", "status_suspension", "iss", "iat", "nbf", "exp", "vct", "sub", "cnf"}
        return {
            "signature": {"valid": True, "kid": checked.header.get("kid"), "alg": checked.header.get("alg")},
            "issuer": {"did": claims.get("iss"), "trusted": claims.get("iss") == settings.issuer_did},
            "expiry": expiry,
            "status": status,
            "type": claims.get("vct"),
            "assurance_level": claims.get("assurance_level"),
            "environment": claims.get("env"),
            "disclosed_claims": {k: v for k, v in claims.items() if k not in hidden and k in checked.disclosed},
            "ok": expiry["valid"] and status.get("revocation") != "set" and status.get("suspension") != "set",
        }
    document = body.vc or {}
    proof = document.get("proof") or {}
    kid = str(proof.get("verificationMethod", "")).rpartition("#")[2]
    key = keys.get(kid)
    valid = bool(key) and integrity.verify(document, key)  # type: ignore[arg-type]
    until = document.get("validUntil")
    expired = bool(until and str(until) <= now.isoformat().replace("+00:00", "Z"))
    states: dict[str, str] = {}
    for entry in document.get("credentialStatus", []) if isinstance(document.get("credentialStatus"), list) else []:
        states[str(entry.get("statusPurpose"))] = await _bit(
            session, str(entry.get("statusListCredential", "")), int(entry.get("statusListIndex", 0))
        )
    return {
        "signature": {"valid": valid, "kid": kid},
        "issuer": {"did": document.get("issuer"), "trusted": document.get("issuer") == settings.issuer_did},
        "expiry": {"valid": not expired, "expires_at": until},
        "status": states or None,
        "ok": valid and not expired and states.get("revocation") != "set" and states.get("suspension") != "set",
        "disclosed_claims": (document.get("credentialSubject") or {}) if valid else {},
    }


@router.get(
    "/status-lists/{list_id}",
    summary="A Bitstring Status List (VC, or application/statuslist+jwt)",
    responses={
        200: {"content": {"application/vc+ld+json": {}, "application/statuslist+jwt": {}}},
        **problem_responses(404),
    },
)
async def get_status_list(
    list_id: str,
    session: SystemDB,
    request: Request,
    response: Response,
    accept: Annotated[str | None, Header()] = None,
) -> Response:
    await rate_check(request, response, "public_read", ip_hash(request))
    settings = get_settings()
    if accept and "statuslist+jwt" in accept:
        token = await issuer.status_list_token(session, settings, list_id)
        if token is None:
            raise Problem(404, "not-found", "Not found")
        return Response(
            token, media_type="application/statuslist+jwt", headers={"Cache-Control": "public, max-age=300"}
        )
    found = await issuer.published_status_list(session, settings, list_id)
    if found is None:
        raise Problem(404, "not-found", "Not found")
    return Response(
        json.dumps(found[1], ensure_ascii=False),
        media_type="application/vc+ld+json",
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.get("/issuer", summary="The issuer's DID and the status lists in use")
async def issuer_info(session: SystemDB) -> dict[str, Any]:
    settings = get_settings()
    lists = (await session.scalars(select(StatusList))).all()
    return {
        "did": settings.issuer_did,
        "document": f"{str(settings.credentials_base_url).rstrip('/').removesuffix('/api')}/.well-known/did.json",
        "status_lists": [
            {"id": s.id, "purpose": s.purpose, "url": issuer.status_list_url(settings, s.id)} for s in lists
        ],
    }


@wellknown.get(
    "/.well-known/did.json",
    summary="The issuer's did:web document",
    include_in_schema=True,
    responses={200: {"content": {"application/did+json": {}}}},
)
async def did_json(session: SystemDB, request: Request, response: Response) -> Response:
    await rate_check(request, response, "public_read", ip_hash(request))
    document = await issuer.did_document(session, get_settings())
    return Response(
        json.dumps(document), media_type="application/did+json", headers={"Cache-Control": "public, max-age=300"}
    )


_ = jose
