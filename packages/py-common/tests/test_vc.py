import json
from datetime import UTC, datetime

import pytest

from tik_common.vc import did, integrity, jose, sdjwt, statuslist

KEY = jose.load_private_key(jose.generate_private_pem())
KID = "2026-1"
PUB = {KID: KEY.public_key()}


def issued() -> sdjwt.Issued:
    return sdjwt.issue(
        key=KEY,
        kid=KID,
        claims={"iss": "did:web:tik.example", "vct": "https://tik.example/vct/degree", "iat": 1, "exp": 4_102_444_800},
        disclosable={"institution": "دانشگاه شیراز", "degree": "کارشناسی", "graduation_year": 1401, "secret": "x"},
    )


def test_jws_roundtrip_and_tamper() -> None:
    token = jose.jws_sign({"a": 1}, {"kid": KID}, KEY)
    assert jose.jws_verify(token, PUB)[1] == {"a": 1}
    head, _payload, sig = token.split(".")
    forged = ".".join([head, jose.b64u(json.dumps({"a": 2}).encode()), sig])
    with pytest.raises(jose.JoseError):
        jose.jws_verify(forged, PUB)
    with pytest.raises(jose.JoseError):
        jose.jws_verify(token, {})
    with pytest.raises(jose.JoseError):
        jose.jws_verify("not-a-jws", PUB)


def test_selective_disclosure_reveals_only_the_chosen_claims() -> None:
    item = issued()
    shown = sdjwt.present(item, ["institution", "degree"])
    result = sdjwt.verify(shown, PUB, now=1000)
    assert result.claims["institution"] == "دانشگاه شیراز"
    assert "graduation_year" not in result.claims and "secret" not in result.claims
    assert set(result.disclosed) == {"institution", "degree"}
    sent = [json.loads(jose.b64u_decode(d))[1] for d in shown.split("~")[1:-1]]
    assert sorted(sent) == ["degree", "institution"]  # nothing else travels with the JWT


def test_sdjwt_rejects_foreign_or_repeated_disclosures_and_expiry() -> None:
    item = issued()
    other = issued()
    with pytest.raises(sdjwt.SdJwtError):
        sdjwt.verify(item.jwt + "~" + other.disclosures[0] + "~", PUB, now=1000)
    with pytest.raises(sdjwt.SdJwtError):
        sdjwt.verify(item.jwt + "~" + item.disclosures[0] + "~" + item.disclosures[0] + "~", PUB, now=1000)
    with pytest.raises(sdjwt.SdJwtError):
        sdjwt.verify(sdjwt.present(item, ["degree"]), PUB, now=5_000_000_000)
    with pytest.raises(sdjwt.SdJwtError):
        sdjwt.verify(item.jwt, PUB)  # missing the trailing ~
    with pytest.raises(sdjwt.SdJwtError):
        sdjwt.verify(sdjwt.present(item, []), {}, now=1000)


def test_status_list_bits_encoding_and_random_indexes() -> None:
    lst = statuslist.StatusList()
    assert lst.size == 131_072 and not lst.get(5)
    lst.set(5)
    lst.set(131_071)
    assert lst.get(5) and lst.get(131_071) and not lst.get(6)
    back = statuslist.StatusList.decode(lst.encode())
    assert back.get(5) and back.get(131_071) and not back.get(0)
    lst.set(5, False)
    assert not lst.get(5)
    taken: set[int] = set()
    for _ in range(50):
        taken.add(lst.random_free_index(taken))
    assert len(taken) == 50 and taken != set(range(50))
    with pytest.raises(IndexError):
        lst.get(131_072)
    with pytest.raises(ValueError):
        statuslist.StatusList(size=64)
    assert statuslist.token_status_claim("https://x/l/1", 7) == {"status_list": {"idx": 7, "uri": "https://x/l/1"}}
    assert lst.encode_token_list()


def test_data_integrity_signs_and_detects_change() -> None:
    now = datetime(2026, 12, 7, tzinfo=UTC)
    credential = statuslist.status_list_credential(
        issuer="did:web:tik.example",
        list_url="https://tik.example/v1/status-lists/sl_1",
        purpose="revocation",
        status_list=statuslist.StatusList(),
        valid_from=now,
    )
    secured = integrity.secure(credential, KEY, verification_method=f"did:web:tik.example#{KID}", created=now)
    assert integrity.verify(secured, KEY.public_key())
    secured["credentialSubject"]["statusPurpose"] = "suspension"
    assert not integrity.verify(secured, KEY.public_key())
    assert not integrity.verify({"proof": {"cryptosuite": "other"}}, KEY.public_key())
    assert integrity.base58_decode(integrity.base58_encode(b"\x00\x00hello")) == b"\x00\x00hello"
    with pytest.raises(ValueError):
        integrity.canonicalize({"x": 1.5})


def test_did_document_lists_old_keys_for_verification_only() -> None:
    other = jose.load_private_key(jose.generate_private_pem())
    document = did.did_document(
        did.did_web("tik.localhost:3900"),
        [
            {"jwk": jose.public_jwk(KEY, "k1"), "status": "retired"},
            {"jwk": jose.public_jwk(other, "k2"), "status": "active"},
        ],
    )
    assert document["id"] == "did:web:tik.localhost%3A3900"
    assert did.host_of(document["id"]) == "tik.localhost:3900"
    assert [m["id"].split("#")[1] for m in document["verificationMethod"]] == ["k1", "k2"]
    assert document["assertionMethod"] == ["did:web:tik.localhost%3A3900#k2"]
    assert (
        jose.public_key_from_jwk(document["verificationMethod"][1]["publicKeyJwk"]).public_numbers()
        == other.public_key().public_numbers()
    )
