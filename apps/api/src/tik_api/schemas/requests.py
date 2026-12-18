from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from tik_api.domain.statuses import RequestStatus
from tik_api.listing import Counted
from tik_api.schemas.common import CheckType, Locale, Money, Out, Purpose, Str200


class CheckWish(BaseModel):
    type: CheckType
    count: int = Field(default=1, ge=1, le=5)
    min_referees: int = Field(default=2, ge=2, le=5)
    require_manager: bool = False


class CandidateIn(BaseModel):
    name: Str200
    mobile: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _one_contact(self) -> CandidateIn:
        if not (self.mobile or self.email):
            raise ValueError("a mobile number or an e-mail address is required")
        return self


class RequestCreate(BaseModel):
    package_id: str | None = Field(default=None, max_length=40)
    checks: list[CheckWish] | None = Field(default=None, max_length=12)
    purpose: Purpose | None = None  # a request without a purpose is refused with purpose-required
    role_title: str | None = Field(default=None, max_length=160)
    candidate: CandidateIn
    external_ref: str | None = Field(default=None, max_length=120)
    locale: Locale = "fa"

    @model_validator(mode="after")
    def _package_or_checks(self) -> RequestCreate:
        if not self.package_id and not self.checks:
            raise ValueError("package_id or checks is required")
        return self


class CheckOut(Out):
    id: str
    type: CheckType
    status: str
    result: str | None = None
    method: str | None = None
    assurance_level: str | None = None
    source: str | None = None
    environment: str = "production"
    explanation: dict[str, str] | None = None
    reason_code: str | None = None
    completed_at: datetime | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    completed_count: int | None = None
    total_count: int | None = None

    @field_validator("params", mode="after")
    @classmethod
    def _no_identifiers(cls, value: dict[str, Any]) -> dict[str, Any]:
        """Keyed hashes of identifiers (national id, mobile) stay in the database; screens never need them."""
        return {k: v for k, v in value.items() if not k.endswith("_hmac")}


class InviteOut(BaseModel):
    channels: list[str]
    expires_at: datetime | None = None
    status: str | None = None


class RequestOut(BaseModel):
    id: str
    status: str
    purpose: str
    role_title: str | None = None
    package_id: str | None = None
    external_ref: str | None = None
    candidate_name: str | None = None
    candidate_contact: str | None = None  # masked: 0912•••4567
    checks: list[CheckOut]
    invite: InviteOut | None = None
    price_estimate: Money
    billing_note: str = "charged_per_check_on_start"
    fit_warnings: list[dict[str, Any]] = Field(default_factory=list)
    test_mode: bool = False
    consented_checks: int = 0
    total_checks: int = 0
    disputes_open: int = 0
    due_at: datetime | None = None
    created_at: datetime
    delivered_at: datetime | None = None
    version: int


class RequestSummary(BaseModel):
    id: str
    status: str
    purpose: str
    role_title: str | None = None
    package_id: str | None = None
    external_ref: str | None = None
    candidate_name: str | None = None
    consented_checks: int
    completed_checks: int
    awaiting_input: int = 0
    awaiting_provider: int = 0
    total_checks: int
    due_at: datetime | None = None
    overdue: bool = False
    created_at: datetime


class RequestPage(Counted[RequestSummary]):
    by_status: dict[str, int]  # the hits of the search by state, whichever state is chosen


class NoticeCreate(BaseModel):
    check_ids: list[str] = Field(min_length=1, max_length=12)
    response_days: int = Field(default=5, ge=1, le=60)
    message: str | None = Field(default=None, max_length=1000)


class NoticeOut(BaseModel):
    id: str
    request_id: str
    check_ids: list[str]
    sent_at: datetime
    response_due_at: datetime
    status: Literal["sent", "responded", "lapsed"]


class ReaderIn(BaseModel):
    user_id: str = Field(min_length=3, max_length=80)


Literal  # noqa: B018 - re-exported typing helper


class RequestFilters(BaseModel):
    """A fresh list query. Never persist a cursor, a snapshot, or selected candidates."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    q: str | None = Field(default=None, min_length=1, max_length=100)
    status: RequestStatus | None = None
    check_status: Literal["awaiting_input", "awaiting_provider"] | None = None
    overdue: bool | None = None
    sort: Literal["-created", "created", "due", "left", "-left"] | None = None


class RequestViewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)
    filters: RequestFilters


class RequestViewOut(RequestViewCreate):
    id: str


class RequestViews(BaseModel):
    items: list[RequestViewOut]
