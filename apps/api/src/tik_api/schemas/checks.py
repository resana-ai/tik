import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from tik_api.schemas.common import CheckType, Out, Str200

_PERIOD = re.compile(r"^1[34]\d\d-(0[1-9]|1[0-2])$")


class IdentityInputs(BaseModel):
    national_id: str = Field(min_length=8, max_length=16)
    mobile: str | None = Field(default=None, max_length=32)  # defaults to the account's verified mobile
    name_en: str | None = Field(default=None, max_length=120)  # chosen among the proposed spellings
    card_front_file_id: str | None = Field(default=None, max_length=60)
    card_back_file_id: str | None = Field(default=None, max_length=60)
    accepted_consent: bool = False  # self-initiated checks only


class DegreeInputs(BaseModel):
    university: Str200
    level: Literal["associate", "bachelor", "master", "doctorate", "professional_doctorate", "diploma"]
    field: Str200
    graduation_year: int = Field(ge=1300, le=1500)  # Jalali
    degree_number: str | None = Field(default=None, max_length=60)
    document_file_ids: list[str] = Field(min_length=1, max_length=3)
    abroad: bool = False


class EmploymentInputs(BaseModel):
    employer: Str200
    title: Str200
    period_from: str  # Jalali year-month: 1399-07
    period_to: str | None = None
    current: bool = False
    employment_type: Literal["employee", "contractor", "freelance", "intern"] = "employee"
    method: Literal["work_email", "employer_confirmation", "insurance_document", "client_document"]
    work_email: str | None = Field(default=None, max_length=200)
    hr_contact: str | None = Field(default=None, max_length=200)  # a hint only: it must be independent
    document_file_ids: list[str] = Field(default_factory=list, max_length=3)

    @field_validator("period_from", "period_to")
    @classmethod
    def _period(cls, value: str | None) -> str | None:
        if value is not None and not _PERIOD.match(value):
            raise ValueError("a Jalali year and month such as 1399-07 is required")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> EmploymentInputs:
        if self.current and self.period_to:
            raise ValueError("a current job has no end")
        if not self.current and not self.period_to:
            raise ValueError("period_to is required for a job that ended")
        if self.period_to and self.period_to < self.period_from:
            raise ValueError("the period ends before it starts")
        if self.method == "work_email" and not (self.current and self.work_email):
            raise ValueError("work e-mail confirms a current job and needs the address")
        if self.method in {"insurance_document", "client_document"} and not self.document_file_ids:
            raise ValueError("a document is required")
        return self


class CertificateInputs(BaseModel):
    name: Str200
    issuer: Str200
    issued_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    expires_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    verification_ref: str | None = Field(default=None, max_length=500)  # the issuer's public id or link
    document_file_ids: list[str] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def _evidence(self) -> CertificateInputs:
        if not self.verification_ref and not self.document_file_ids:
            raise ValueError("a verification id or a document is required")
        return self


class CheckInputsIn(BaseModel):
    identity: IdentityInputs | None = None
    degree: DegreeInputs | None = None
    employment: EmploymentInputs | None = None
    certificate: CertificateInputs | None = None

    def for_type(self, check_type: str) -> Any:
        return getattr(self, check_type, None)


class OtpChallengeOut(BaseModel):
    challenge_id: str
    destination_masked: str
    expires_at: datetime


class InputsOut(BaseModel):
    check_id: str
    status: str
    next: Literal["otp", "work_email_otp", "queued", "manual_review", "waiting_for_source", "referees", "done"]
    challenge: OtpChallengeOut | None = None


class ConfirmOtpIn(BaseModel):
    challenge_id: str = Field(min_length=3, max_length=80)
    code: str = Field(min_length=4, max_length=10)


class StepUpStart(BaseModel):
    purpose: Literal["consent", "consent_revoke", "share", "export", "degree_authorization", "referee", "hr"]
    invite_token: str | None = Field(default=None, max_length=200)
    check_ids: list[str] = Field(default_factory=list, max_length=12)
    decline_check_ids: list[str] = Field(default_factory=list, max_length=12)
    consent_id: str | None = Field(default=None, max_length=40)
    share: dict[str, Any] | None = None  # the ShareCreate body about to be confirmed
    credential_id: str | None = Field(default=None, max_length=40)
    check_id: str | None = Field(default=None, max_length=40)
    lang: Literal["fa", "en"] = "fa"
    self_check_type: CheckType | None = None
    share_id: str | None = Field(default=None, max_length=40)
    degree: dict[str, Any] | None = None  # {file_ids, university, degree_number}: what the signed authorisation covers


class StepUpVerify(BaseModel):
    code: str = Field(min_length=4, max_length=10)


class StepUpToken(BaseModel):
    step_up_token: str
    expires_in: int = 600


class DeclineIn(BaseModel):
    invite_token: str = Field(min_length=10, max_length=200)
    decline_check_ids: list[str] = Field(min_length=1, max_length=12)


class ConsentIn(BaseModel):
    invite_token: str = Field(min_length=10, max_length=200)
    check_ids: list[str] = Field(min_length=1, max_length=12)
    decline_check_ids: list[str] = Field(default_factory=list, max_length=12)
    lang: Literal["fa", "en"] = "fa"
    device_id: str | None = Field(default=None, max_length=100)


class ConsentOut(Out):
    id: str
    request_id: str
    check_ids: list[str]
    granted_at: datetime
    revoked_at: datetime | None = None
    consent_text_versions: dict[str, Any]
    core_grant_id: str | None = None


class SelfCheckIn(BaseModel):
    type: CheckType
    inputs: CheckInputsIn = Field(default_factory=CheckInputsIn)
    accepted_consent: bool = False
    lang: Literal["fa", "en"] = "fa"
    referees: list[RefereeIn] = Field(default_factory=list, max_length=5)


class RefereeIn(BaseModel):
    name: Str200
    relationship: Literal["manager", "peer", "report", "client"]
    company: str | None = Field(default=None, max_length=200)
    period: str | None = Field(default=None, max_length=40)
    contact: str = Field(min_length=5, max_length=200)  # mobile or e-mail


class RefereesIn(BaseModel):
    referees: list[RefereeIn] = Field(min_length=1, max_length=5)


class RefereePatch(BaseModel):
    contact: str | None = Field(default=None, min_length=5, max_length=200)
    replace_with: RefereeIn | None = None


class DisputeIn(BaseModel):
    check_id: str = Field(max_length=40)
    reason: str = Field(min_length=10, max_length=2000)
    evidence_file_ids: list[str] = Field(default_factory=list, max_length=5)


class EvidenceIn(BaseModel):
    file_ids: list[str] = Field(min_length=1, max_length=5)
    note: str | None = Field(default=None, max_length=1000)


class NoticeResponseIn(BaseModel):
    response: str = Field(min_length=3, max_length=3000)


class FulfillIn(BaseModel):
    credential_id: str = Field(max_length=40)
    fields: list[str] | None = None


class UploadOut(BaseModel):
    file_id: str
    kind: str
    scan: Literal["clean", "pending", "infected"]
    content_type: str


SelfCheckIn.model_rebuild()


class TxnIn(BaseModel):
    provider: str = Field(max_length=60)
    kind: str = Field(max_length=24)
    result_code: str = Field(max_length=40)
    cost: int = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)
    attempt: int = Field(default=1, ge=1)
    environment: Literal["production", "sandbox"] = "production"


class ResultIn(BaseModel):
    """What the checks worker reports for a job: an outcome, its source and its honesty labels.

    Raw provider answers never come here: only result codes, matched/not matched, and the values
    that belong in the report (a verified name, a verified title)."""

    job_id: str = Field(max_length=40)
    outcome: Literal["completed", "awaiting_provider", "manual_review", "retry", "failed"]
    result: Literal["verified", "discrepancy", "not_verified", "unable_to_verify"] | None = None
    method: str | None = Field(default=None, max_length=24)
    assurance_level: Literal["self_declared", "document_reviewed", "source_verified"] | None = None
    source: str | None = Field(default=None, max_length=120)
    environment: Literal["production", "sandbox"] = "production"
    reason_code: str | None = Field(default=None, max_length=40)
    verified: dict[str, str] = Field(default_factory=dict)
    matches: dict[str, Literal["exact", "fuzzy", "mismatch"]] = Field(default_factory=dict)
    txns: list[TxnIn] = Field(default_factory=list, max_length=10)
    retry_after_seconds: int | None = Field(default=None, ge=0, le=86_400)
    ops_kind: str | None = Field(default=None, max_length=32)
    ops_context: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list, max_length=10)


class ClaimJobIn(BaseModel):
    # IDs and kinds only. Secrets and destinations stay inside the checks worker.
    adapters: dict[str, Literal["identity_match", "identity_inquiry", "degree_registry", "certificate_verifier"]] = (
        Field(default_factory=dict, max_length=100)
    )

    @field_validator("adapters")
    @classmethod
    def valid_adapters(cls, value: dict[str, Any]) -> dict[str, Any]:
        for name in value:
            if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,60}", name) or name.lower().startswith("sandbox"):
                raise ValueError("Invalid provider ID")
        return value

    worker_id: str = Field(max_length=80)
    kinds: list[str] = Field(default_factory=list, max_length=8)


class ReferenceWorkOut(BaseModel):
    reference_id: str
    check_id: str
    request_id: str
    status: str
    lang: str
    questions: list[dict[str, Any]]
    answers: dict[str, Any]
    device_hmac: str | None = None
    duration_seconds: int | None = None
    candidate_device_hmacs: list[str] = Field(default_factory=list)
    other_device_hmacs: list[str] = Field(default_factory=list)
    other_free_texts: list[str] = Field(default_factory=list)
    contact_email: str | None = None
    relationship: str
    share_summary_consent: bool = False


class ReferencePointIn(BaseModel):
    text: str = Field(max_length=600)
    citations: list[dict[str, str]] = Field(min_length=1, max_length=6)


class ReferenceSummaryIn(BaseModel):
    redacted_answers: dict[str, Any] | None = None
    redaction: dict[str, Any] = Field(default_factory=dict)
    fraud_flags: list[str] = Field(default_factory=list, max_length=6)
    points: list[ReferencePointIn] = Field(default_factory=list, max_length=12)
    generated_by: Literal["ai", "rules"] = "rules"
    prompt_version: str | None = Field(default=None, max_length=80)
    summary_ready: bool = False
