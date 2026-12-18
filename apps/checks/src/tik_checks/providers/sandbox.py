"""SANDBOX providers: deterministic answers from test inputs, for development and tests only.

Nothing here talks to a registry. Every answer is marked ``sandbox`` and the API stores it with
``environment = sandbox`` so it is shown as «test result, not from a real source» everywhere and can
never enter a real wallet or profile. They exist only where ``TIK_CHECKS_ALLOW_SANDBOX`` is true (the
API refuses them in production too).

Rules, so a test can choose its outcome with its input:

* identity match: a mobile ending ``0000`` does not match the national code (a SIM in another name);
  ending ``9999`` fails transiently (the provider is down); a national code starting ``0000`` is unknown
* identity inquiry: answers with the name the caller expects (or a fixed one), except a national code
  whose first digit is ``9``, which answers with a different, fixed name
* degree: the degree number's last digit decides: ``0`` no official route, ``1`` field differs,
  ``2`` no such record, otherwise the registry confirms the claim
* certificate: the reference ending ``X`` is unknown, ``E`` expired, otherwise valid
"""

from tik_checks.providers.base import (
    CertificateAnswer,
    DegreeAnswer,
    InquiryAnswer,
    MatchAnswer,
    ProviderError,
)

MARK = "sandbox"
DIFFERENT_NAME = ("علی", "احمدی")


class SandboxIdentityMatch:
    id = "sandbox-identity-match"
    kind = "identity_match"
    sandbox = True

    async def match(self, *, national_id: str, mobile: str, key: str) -> MatchAnswer:
        if mobile.endswith("9999"):
            raise ProviderError("timeout", transient=True)
        if national_id.startswith("0000"):
            return MatchAnswer(self.id, "unknown_national_id", sandbox=True, matched=False, txn_id=f"sbx-{key[-8:]}")
        if mobile.endswith("0000"):
            return MatchAnswer(self.id, "mobile_mismatch", sandbox=True, matched=False, txn_id=f"sbx-{key[-8:]}")
        return MatchAnswer(self.id, "matched", sandbox=True, matched=True, txn_id=f"sbx-{key[-8:]}")


class SandboxIdentityInquiry:
    id = "sandbox-identity-inquiry"
    kind = "identity_inquiry"
    sandbox = True

    async def inquire(
        self, *, national_id: str, expected_name: str | None, birth_date: str | None, key: str
    ) -> InquiryAnswer:
        if national_id.startswith("9") or not expected_name:
            first, last = DIFFERENT_NAME
        else:
            parts = expected_name.split()
            first, last = parts[0], " ".join(parts[1:]) or parts[0]
        return InquiryAnswer(
            self.id, "found", sandbox=True, found=True, first_name=first, last_name=last, txn_id=f"sbx-{key[-8:]}"
        )


class SandboxDegreeRegistry:
    id = "sandbox-degree-registry"
    kind = "degree_registry"
    sandbox = True

    async def verify(
        self,
        *,
        university_id: str,
        degree_number: str | None,
        level: str,
        field: str,
        graduation_year: str,
        holder_name: str | None,
        key: str,
    ) -> DegreeAnswer:
        last = (degree_number or "")[-1:]
        txn = f"sbx-{key[-8:]}"
        if last == "0" or not degree_number:
            return DegreeAnswer(self.id, "no_official_route", sandbox=True, status="no_route", txn_id=txn)
        if last == "2":
            return DegreeAnswer(self.id, "not_found", sandbox=True, status="not_found", txn_id=txn)
        if last == "1":
            return DegreeAnswer(
                self.id,
                "field_differs",
                sandbox=True,
                status="mismatch",
                verified={"field": "علوم کامپیوتر" if field != "علوم کامپیوتر" else "مهندسی کامپیوتر"},
                txn_id=txn,
            )
        return DegreeAnswer(
            self.id,
            "found",
            sandbox=True,
            status="found",
            verified={
                "institution_id": university_id,
                "degree": level,
                "field": field,
                "graduation_year": graduation_year,
            },
            txn_id=txn,
        )


class SandboxCertificateVerifier:
    id = "sandbox-certificate-verifier"
    kind = "certificate_verifier"
    sandbox = True

    async def verify(
        self, *, reference: str, name: str, issuer: str, holder_name: str | None, key: str
    ) -> CertificateAnswer:
        txn = f"sbx-{key[-8:]}"
        if reference.endswith("X"):
            return CertificateAnswer(self.id, "not_found", sandbox=True, status="not_found", txn_id=txn)
        if reference.endswith("E"):
            return CertificateAnswer(
                self.id,
                "expired",
                sandbox=True,
                status="expired",
                verified={"name": name, "issuer": issuer},
                txn_id=txn,
            )
        return CertificateAnswer(
            self.id, "valid", sandbox=True, status="valid", verified={"name": name, "issuer": issuer}, txn_id=txn
        )


def all_sandbox() -> list[object]:
    return [SandboxIdentityMatch(), SandboxIdentityInquiry(), SandboxDegreeRegistry(), SandboxCertificateVerifier()]
