"""The interfaces every provider adapter implements, and the honest shape of an answer.

An answer carries only a result code, a yes/no and the values that belong in a report. The raw
response of a provider is never kept (spec §10), and the adapter never sees more than it needs: a
national code and a mobile number for a match, a name for an inquiry.
"""

from dataclasses import dataclass, field
from typing import Literal, Protocol

Kind = Literal["identity_match", "identity_inquiry", "degree_registry", "certificate_verifier"]


class ProviderError(Exception):
    """A call that did not give an answer. ``transient`` errors are retried with backoff and may fail
    over to the next provider; others are final for this provider."""

    def __init__(self, code: str, *, transient: bool = True) -> None:
        super().__init__(code)
        self.code, self.transient = code, transient


@dataclass(frozen=True, slots=True)
class Answer:
    """Common to every kind: who answered, what they cost, whether it was a sandbox."""

    provider: str
    code: str  # a result code, e.g. "matched"
    sandbox: bool = False
    cost: int = 0
    txn_id: str = ""


@dataclass(frozen=True, slots=True)
class MatchAnswer(Answer):
    matched: bool = False


@dataclass(frozen=True, slots=True)
class InquiryAnswer(Answer):
    found: bool = False
    first_name: str = ""
    last_name: str = ""

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


@dataclass(frozen=True, slots=True)
class DegreeAnswer(Answer):
    status: Literal["found", "mismatch", "not_found", "no_route"] = "no_route"
    verified: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CertificateAnswer(Answer):
    status: Literal["valid", "expired", "not_found", "mismatch"] = "not_found"
    verified: dict[str, str] = field(default_factory=dict)


class Provider(Protocol):
    id: str
    kind: Kind
    sandbox: bool


class IdentityMatchProvider(Provider, Protocol):
    async def match(self, *, national_id: str, mobile: str, key: str) -> MatchAnswer: ...


class IdentityInquiryProvider(Provider, Protocol):
    async def inquire(
        self, *, national_id: str, expected_name: str | None, birth_date: str | None, key: str
    ) -> InquiryAnswer: ...


class DegreeRegistryProvider(Provider, Protocol):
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
    ) -> DegreeAnswer: ...


class CertificateVerifier(Provider, Protocol):
    async def verify(
        self, *, reference: str, name: str, issuer: str, holder_name: str | None, key: str
    ) -> CertificateAnswer: ...
