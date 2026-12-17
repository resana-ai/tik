"""W3C Data Integrity proofs, cryptosuite ``ecdsa-jcs-2019`` (ECDSA P-256 over RFC 8785 JSON).

Used for the W3C VC Data Model 2.0 form of a credential (``ldp_vc``) and for the published Bitstring
Status List credentials.
"""

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec

from tik_common.vc import jose

CRYPTOSUITE = "ecdsa-jcs-2019"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def canonicalize(value: Any) -> bytes:
    """RFC 8785 for the documents of this service (strings, integers, booleans, null, arrays,
    objects with ASCII keys); floats are rejected because their canonical form is not needed."""

    def check(item: Any) -> None:
        if isinstance(item, float):
            raise ValueError("floats are not part of tik documents")  # noqa: TRY004 - callers catch ValueError
        if isinstance(item, dict):
            for k, v in item.items():
                check(k)
                check(v)
        elif isinstance(item, list):
            for v in item:
                check(v)

    check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def base58_encode(data: bytes) -> str:
    n, out = int.from_bytes(data, "big"), ""
    while n:
        n, rem = divmod(n, 58)
        out = _B58[rem] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out


def base58_decode(text: str) -> bytes:
    n = 0
    for ch in text:
        n = n * 58 + _B58.index(ch)
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return b"\0" * (len(text) - len(text.lstrip("1"))) + body


def _hash_data(document: Mapping[str, Any], config: Mapping[str, Any]) -> bytes:
    return hashlib.sha256(canonicalize(config)).digest() + hashlib.sha256(canonicalize(document)).digest()


def secure(
    document: Mapping[str, Any],
    key: ec.EllipticCurvePrivateKey,
    *,
    verification_method: str,
    created: datetime,
) -> dict[str, Any]:
    """Return ``document`` with a ``proof`` (purpose ``assertionMethod``)."""
    unsecured = {k: v for k, v in document.items() if k != "proof"}
    config: dict[str, Any] = {
        "type": "DataIntegrityProof",
        "cryptosuite": CRYPTOSUITE,
        "created": created.isoformat().replace("+00:00", "Z"),
        "verificationMethod": verification_method,
        "proofPurpose": "assertionMethod",
        "@context": unsecured.get("@context"),
    }
    signature = jose.sign(key, _hash_data(unsecured, config))
    proof = {k: v for k, v in config.items() if k != "@context"}
    proof["proofValue"] = "z" + base58_encode(signature)
    return {**unsecured, "proof": proof}


def verify(document: Mapping[str, Any], public_key: ec.EllipticCurvePublicKey) -> bool:
    proof = document.get("proof")
    if not isinstance(proof, dict) or proof.get("cryptosuite") != CRYPTOSUITE:
        return False
    value = str(proof.get("proofValue", ""))
    if not value.startswith("z"):
        return False
    try:
        signature = base58_decode(value[1:])
    except ValueError:
        return False
    unsecured = {k: v for k, v in document.items() if k != "proof"}
    config = {**{k: v for k, v in proof.items() if k != "proofValue"}, "@context": unsecured.get("@context")}
    return jose.verify(public_key, _hash_data(unsecured, config), signature)
