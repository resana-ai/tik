"""SD-JWT VC (IETF ``draft-ietf-oauth-sd-jwt-vc``): issue, select disclosures, verify.

A credential is one issuer-signed JWT plus one *disclosure* per selectively disclosable claim.
The holder (here: the custodial wallet) gives a verifier ``<jwt>~<disclosure>~...~`` containing only
the disclosures it chose; claims it did not disclose stay hidden behind their digests.
"""

import hashlib
import json
import secrets
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec

from tik_common.vc import jose

SD_ALG = "sha-256"
TYP = "dc+sd-jwt"


@dataclass(frozen=True, slots=True)
class Issued:
    jwt: str
    disclosures: tuple[str, ...]  # base64url disclosure strings, in claim order
    names: tuple[str, ...]  # claim name of each disclosure

    def compact(self) -> str:
        return "~".join([self.jwt, *self.disclosures]) + "~"


def digest(disclosure: str) -> str:
    return jose.b64u(hashlib.sha256(disclosure.encode()).digest())


def make_disclosure(name: str, value: Any, salt: str | None = None) -> str:
    return jose.b64u(jose.dumps([salt or jose.b64u(secrets.token_bytes(16)), name, value]))


def issue(
    *,
    key: ec.EllipticCurvePrivateKey,
    kid: str,
    claims: Mapping[str, Any],
    disclosable: Mapping[str, Any],
    decoys: int = 2,
) -> Issued:
    """Sign ``claims`` (always visible) and hide ``disclosable`` behind digests."""
    disclosures = [make_disclosure(name, value) for name, value in disclosable.items()]
    digests = [digest(d) for d in disclosures] + [jose.b64u(secrets.token_bytes(32)) for _ in range(decoys)]
    digests.sort()  # order must not reveal which digest is real
    payload = {**claims, "_sd": digests, "_sd_alg": SD_ALG}
    token = jose.jws_sign(payload, {"typ": TYP, "kid": kid}, key)
    return Issued(token, tuple(disclosures), tuple(disclosable))


def present(issued: Issued, reveal: Sequence[str]) -> str:
    """The SD-JWT a verifier receives: the JWT and only the named claims' disclosures."""
    chosen = [d for d, n in zip(issued.disclosures, issued.names, strict=True) if n in reveal]
    return "~".join([issued.jwt, *chosen]) + "~"


@dataclass(frozen=True, slots=True)
class Verified:
    header: dict[str, Any]
    claims: dict[str, Any]  # visible claims plus the disclosed ones (no _sd, no _sd_alg)
    disclosed: tuple[str, ...]


class SdJwtError(ValueError):
    pass


def verify(
    presentation: str,
    keys: Mapping[str, ec.EllipticCurvePublicKey],
    *,
    now: float | None = None,
    check_time: bool = True,
) -> Verified:
    """Signature, digests of every disclosure, ``exp`` and ``nbf`` (unless ``check_time`` is false, for a
    verifier that reports expiry apart from the signature); raises :class:`SdJwtError`."""
    parts = presentation.split("~")
    if len(parts) < 2 or parts[-1] != "":
        # a trailing KB-JWT is not used by this wallet (custodial, no holder binding)
        raise SdJwtError("not an SD-JWT presentation")
    token, disclosures = parts[0], parts[1:-1]
    try:
        header, payload = jose.jws_verify(token, keys)
    except jose.JoseError as exc:
        raise SdJwtError(str(exc)) from exc
    if payload.get("_sd_alg", SD_ALG) != SD_ALG:
        raise SdJwtError("unsupported _sd_alg")
    allowed = set(payload.get("_sd", []))
    claims = {k: v for k, v in payload.items() if k not in {"_sd", "_sd_alg"}}
    disclosed: list[str] = []
    seen: set[str] = set()
    for disclosure in disclosures:
        d = digest(disclosure)
        if d in seen or d not in allowed:
            raise SdJwtError("a disclosure does not match the signed digests")
        seen.add(d)
        try:
            salt, name, value = json.loads(jose.b64u_decode(disclosure))
        except (ValueError, TypeError) as exc:
            raise SdJwtError("malformed disclosure") from exc
        if not isinstance(salt, str) or not isinstance(name, str) or name in claims:
            raise SdJwtError("malformed or duplicate disclosure")
        claims[name] = value
        disclosed.append(name)
    if not check_time:
        return Verified(header, claims, tuple(disclosed))
    moment = now if now is not None else time.time()
    if isinstance(claims.get("exp"), int | float) and moment >= claims["exp"]:
        raise SdJwtError("expired")
    if isinstance(claims.get("nbf"), int | float) and moment < claims["nbf"]:
        raise SdJwtError("not yet valid")
    return Verified(header, claims, tuple(disclosed))
