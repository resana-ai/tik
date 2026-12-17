"""Bitstring Status List (W3C) and the IETF Token Status List, over one bit array.

Two lists per issuer (``revocation`` and ``suspension``), each with at least 131,072 bits so a
single revocation hides among many credentials; indexes are drawn at random so an index does not
reveal the order credentials were issued in (spec §4).
"""

import builtins
import gzip
import secrets
import zlib
from datetime import datetime
from typing import Any

from tik_common.vc import jose

MIN_SIZE = 131_072
CONTEXT = "https://www.w3.org/ns/credentials/v2"


class StatusList:
    def __init__(self, size: int = MIN_SIZE, bits: bytearray | None = None) -> None:
        if size < MIN_SIZE or size % 8:
            raise ValueError("a status list holds at least 131,072 bits")
        self.size = size
        self.bits = bits if bits is not None else bytearray(size // 8)

    def get(self, index: int) -> bool:
        self._check(index)
        return bool(self.bits[index // 8] >> (7 - index % 8) & 1)  # the W3C bit order: MSB first

    def set(self, index: int, value: bool = True) -> None:
        self._check(index)
        mask = 1 << (7 - index % 8)
        self.bits[index // 8] = (self.bits[index // 8] | mask) if value else (self.bits[index // 8] & ~mask)

    def _check(self, index: int) -> None:
        if not 0 <= index < self.size:
            raise IndexError("status index out of range")

    def encode(self) -> str:
        """The ``encodedList`` of a BitstringStatusListCredential: multibase base64url of gzip."""
        return "u" + jose.b64u(gzip.compress(bytes(self.bits), mtime=0))

    @classmethod
    def decode(cls, encoded: str) -> StatusList:
        if not encoded.startswith("u"):
            raise ValueError("expected a multibase base64url value")
        raw = gzip.decompress(jose.b64u_decode(encoded[1:]))
        return cls(len(raw) * 8, bytearray(raw))

    def encode_token_list(self) -> str:
        """The ``lst`` of an IETF Status List Token (1 bit per entry, DEFLATE)."""
        return jose.b64u(zlib.compress(bytes(self.bits), 9))

    def random_free_index(self, taken: builtins.set[int]) -> int:
        if len(taken) >= self.size:
            raise ValueError("the status list is full; start a new one")
        while True:
            index = secrets.randbelow(self.size)
            if index not in taken:
                return index


def status_list_credential(
    *,
    issuer: str,
    list_url: str,
    purpose: str,
    status_list: StatusList,
    valid_from: datetime,
) -> dict[str, Any]:
    """The unsecured BitstringStatusListCredential (secure it with ``integrity.secure``)."""
    return {
        "@context": [CONTEXT],
        "id": list_url,
        "type": ["VerifiableCredential", "BitstringStatusListCredential"],
        "issuer": issuer,
        "validFrom": valid_from.isoformat().replace("+00:00", "Z"),
        "credentialSubject": {
            "id": f"{list_url}#list",
            "type": "BitstringStatusList",
            "statusPurpose": purpose,
            "encodedList": status_list.encode(),
        },
    }


def bitstring_entry(list_url: str, purpose: str, index: int) -> dict[str, str]:
    """``credentialStatus`` of a W3C VC."""
    return {
        "id": f"{list_url}#{index}",
        "type": "BitstringStatusListEntry",
        "statusPurpose": purpose,
        "statusListIndex": str(index),
        "statusListCredential": list_url,
    }


def token_status_claim(list_url: str, index: int) -> dict[str, Any]:
    """The ``status`` claim of an SD-JWT VC (IETF Token Status List reference)."""
    return {"status_list": {"idx": index, "uri": list_url}}
