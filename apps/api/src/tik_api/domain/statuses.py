"""Statuses and their legal transitions (spec §5 "state cycles"). A transition not listed here is a
bug, so services call :func:`ensure_transition` instead of assigning a status."""

from enum import StrEnum

from tik_api.errors import Problem


class RequestStatus(StrEnum):
    AWAITING_CONSENT = "awaiting_consent"
    IN_PROGRESS = "in_progress"
    REPORT_READY = "report_ready"
    DELIVERED = "delivered"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class CheckStatus(StrEnum):
    PENDING_CONSENT = "pending_consent"
    CONSENTED = "consented"
    AWAITING_INPUT = "awaiting_input"
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    AWAITING_PROVIDER = "awaiting_provider"
    MANUAL_REVIEW = "manual_review"
    COMPLETED = "completed"
    DISPUTED = "disputed"
    DECLINED = "declined"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    FULFILLED_BY_CREDENTIAL = "fulfilled_by_credential"


class Result(StrEnum):
    VERIFIED = "verified"
    DISCREPANCY = "discrepancy"
    NOT_VERIFIED = "not_verified"
    UNABLE_TO_VERIFY = "unable_to_verify"


class Assurance(StrEnum):
    SELF_DECLARED = "self_declared"
    DOCUMENT_REVIEWED = "document_reviewed"
    SOURCE_VERIFIED = "source_verified"


ASSURANCE_RANK = {Assurance.SELF_DECLARED: 0, Assurance.DOCUMENT_REVIEWED: 1, Assurance.SOURCE_VERIFIED: 2}


class ReferenceStatus(StrEnum):
    INVITED = "invited"
    OPENED = "opened"
    CONSENTED = "consented"
    SUBMITTED = "submitted"
    FLAGGED = "flagged"
    EXCLUDED = "excluded"
    DECLINED = "declined"
    BOUNCED = "bounced"
    EXPIRED = "expired"


class DisputeStatus(StrEnum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    UPHELD = "upheld"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class OpsStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    AWAITING_SECOND_APPROVAL = "awaiting_second_approval"
    DONE = "done"
    CANCELLED = "cancelled"


REQUEST_FINAL = frozenset({RequestStatus.DELIVERED, RequestStatus.EXPIRED, RequestStatus.CANCELLED})
CHECK_FINAL = frozenset(
    {
        CheckStatus.COMPLETED,
        CheckStatus.DECLINED,
        CheckStatus.CANCELLED,
        CheckStatus.EXPIRED,
        CheckStatus.FULFILLED_BY_CREDENTIAL,
    }
)
# a check that will not start any more work on its own
CHECK_TERMINAL = CHECK_FINAL | {CheckStatus.DISPUTED}

_C = CheckStatus
CHECK_TRANSITIONS: dict[CheckStatus, frozenset[CheckStatus]] = {
    _C.PENDING_CONSENT: frozenset({_C.CONSENTED, _C.DECLINED, _C.EXPIRED, _C.FULFILLED_BY_CREDENTIAL, _C.CANCELLED}),
    _C.CONSENTED: frozenset({_C.AWAITING_INPUT, _C.QUEUED, _C.CANCELLED}),
    _C.AWAITING_INPUT: frozenset({_C.QUEUED, _C.FULFILLED_BY_CREDENTIAL, _C.CANCELLED}),
    _C.QUEUED: frozenset({_C.IN_PROGRESS, _C.AWAITING_PROVIDER, _C.MANUAL_REVIEW, _C.COMPLETED, _C.CANCELLED}),
    _C.IN_PROGRESS: frozenset({_C.AWAITING_PROVIDER, _C.MANUAL_REVIEW, _C.COMPLETED, _C.CANCELLED, _C.QUEUED}),
    _C.AWAITING_PROVIDER: frozenset({_C.IN_PROGRESS, _C.QUEUED, _C.MANUAL_REVIEW, _C.CANCELLED}),
    _C.MANUAL_REVIEW: frozenset({_C.COMPLETED, _C.CANCELLED, _C.IN_PROGRESS}),
    _C.COMPLETED: frozenset({_C.DISPUTED}),
    _C.DISPUTED: frozenset({_C.COMPLETED}),
    _C.DECLINED: frozenset(),
    _C.CANCELLED: frozenset(),
    _C.EXPIRED: frozenset(),
    _C.FULFILLED_BY_CREDENTIAL: frozenset({_C.DISPUTED}),
}

REFERENCE_TRANSITIONS: dict[ReferenceStatus, frozenset[ReferenceStatus]] = {
    ReferenceStatus.INVITED: frozenset(
        {ReferenceStatus.OPENED, ReferenceStatus.BOUNCED, ReferenceStatus.EXPIRED, ReferenceStatus.DECLINED}
    ),
    ReferenceStatus.OPENED: frozenset({ReferenceStatus.CONSENTED, ReferenceStatus.DECLINED, ReferenceStatus.EXPIRED}),
    ReferenceStatus.CONSENTED: frozenset(
        {ReferenceStatus.SUBMITTED, ReferenceStatus.EXPIRED, ReferenceStatus.DECLINED}
    ),
    ReferenceStatus.SUBMITTED: frozenset({ReferenceStatus.FLAGGED}),
    ReferenceStatus.FLAGGED: frozenset({ReferenceStatus.SUBMITTED, ReferenceStatus.EXCLUDED}),
    ReferenceStatus.EXCLUDED: frozenset(),
    ReferenceStatus.DECLINED: frozenset(),
    ReferenceStatus.BOUNCED: frozenset({ReferenceStatus.INVITED, ReferenceStatus.EXPIRED}),
    ReferenceStatus.EXPIRED: frozenset(),
}


def ensure_transition[S: StrEnum](table: dict[S, frozenset[S]], current: S, target: S) -> None:
    if target not in table.get(current, frozenset()):
        raise Problem(
            409,
            "invalid-transition",
            "Not allowed in the current status",
            f"{current} → {target}",
            current=str(current),
            target=str(target),
        )
