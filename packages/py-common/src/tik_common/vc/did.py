"""``did:web`` identifiers and the DID document an issuer publishes at ``/.well-known/did.json``."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from urllib.parse import quote


def did_web(host: str) -> str:
    """``tik.resana.ai`` → ``did:web:tik.resana.ai``; a port is percent-encoded per the method."""
    return "did:web:" + quote(host, safe=".-")


def host_of(did: str) -> str:
    return did.removeprefix("did:web:").replace("%3A", ":").replace("%3a", ":")


def did_document(did: str, keys: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """``keys`` are ``{"jwk": {...kid...}, "status": "active"|"retired"|"compromised", "retired_at"?}``.

    Retired keys stay listed so older credentials still verify; they are removed from
    ``assertionMethod`` so nothing new is signed with them. A compromised key is listed with
    ``revoked`` so a verifier can refuse credentials signed after the incident.
    """
    methods: list[dict[str, Any]] = []
    assertion: list[str] = []
    for entry in keys:
        jwk = entry["jwk"]
        method: dict[str, Any] = {
            "id": f"{did}#{jwk['kid']}",
            "type": "JsonWebKey",
            "controller": did,
            "publicKeyJwk": {k: v for k, v in jwk.items() if k in {"kty", "crv", "x", "y", "kid"}},
        }
        revoked = entry.get("revoked_at")
        if isinstance(revoked, datetime):
            method["revoked"] = revoked.isoformat().replace("+00:00", "Z")
        methods.append(method)
        if entry.get("status") == "active":
            assertion.append(method["id"])
    return {
        "@context": ["https://www.w3.org/ns/did/v1", "https://w3id.org/security/jwk/v1"],
        "id": did,
        "verificationMethod": methods,
        "assertionMethod": assertion,
        "authentication": assertion,
    }
