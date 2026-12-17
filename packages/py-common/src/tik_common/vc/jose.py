"""ES256 (ECDSA P-256 + SHA-256) keys and compact JWS, the common denominator of SD-JWT VC verifiers."""

import base64
import json
from collections.abc import Mapping
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature


class JoseError(ValueError):
    """The token is malformed or its signature does not verify."""


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64u_decode(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except ValueError as exc:
        raise JoseError("invalid base64url") from exc


def generate_private_pem() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def load_private_key(pem: str) -> ec.EllipticCurvePrivateKey:
    key = serialization.load_pem_private_key(pem.encode(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise JoseError("the issuer key must be an ECDSA P-256 private key")
    return key


def public_jwk(key: ec.EllipticCurvePublicKey | ec.EllipticCurvePrivateKey, kid: str) -> dict[str, str]:
    public = key.public_key() if isinstance(key, ec.EllipticCurvePrivateKey) else key
    numbers = public.public_numbers()
    return {
        "kty": "EC",
        "crv": "P-256",
        "x": b64u(numbers.x.to_bytes(32, "big")),
        "y": b64u(numbers.y.to_bytes(32, "big")),
        "kid": kid,
        "alg": "ES256",
        "use": "sig",
    }


def public_key_from_jwk(jwk: Mapping[str, Any]) -> ec.EllipticCurvePublicKey:
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise JoseError("only EC P-256 keys are supported")
    x, y = int.from_bytes(b64u_decode(jwk["x"]), "big"), int.from_bytes(b64u_decode(jwk["y"]), "big")
    return ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()


def sign(key: ec.EllipticCurvePrivateKey, data: bytes) -> bytes:
    """Raw ``r || s`` (64 bytes), the JWS form of an ES256 signature."""
    r, s = decode_dss_signature(key.sign(data, ec.ECDSA(hashes.SHA256())))
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def verify(key: ec.EllipticCurvePublicKey, data: bytes, signature: bytes) -> bool:
    if len(signature) != 64:
        return False
    der = encode_dss_signature(int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big"))
    try:
        key.verify(der, data, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def dumps(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def jws_sign(payload: Mapping[str, Any], header: Mapping[str, Any], key: ec.EllipticCurvePrivateKey) -> str:
    head = {"alg": "ES256", **header}
    signing_input = f"{b64u(dumps(head))}.{b64u(dumps(payload))}"
    return f"{signing_input}.{b64u(sign(key, signing_input.encode()))}"


def jws_parts(token: str) -> tuple[dict[str, Any], dict[str, Any], bytes, bytes]:
    """``(header, payload, signing_input, signature)`` of a compact JWS without verifying it."""
    try:
        head_b64, payload_b64, sig_b64 = token.split(".")
        header = json.loads(b64u_decode(head_b64))
        payload = json.loads(b64u_decode(payload_b64))
    except (ValueError, json.JSONDecodeError) as exc:
        raise JoseError("not a compact JWS") from exc
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise JoseError("not a compact JWS")
    return header, payload, f"{head_b64}.{payload_b64}".encode(), b64u_decode(sig_b64)


def jws_verify(token: str, keys: Mapping[str, ec.EllipticCurvePublicKey]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify with the key named by the header's ``kid``; ``alg`` must be ES256."""
    header, payload, signing_input, signature = jws_parts(token)
    if header.get("alg") != "ES256":
        raise JoseError("unsupported alg")
    key = keys.get(str(header.get("kid", "")))
    if key is None or not verify(key, signing_input, signature):
        raise JoseError("signature does not verify")
    return header, payload
