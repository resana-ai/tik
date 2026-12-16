"""People around a request: the invited candidate, the HR confirmer, the referees and ops work."""

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tik_api.db import Base, TenantMixin, TimestampMixin, VersionMixin, utcnow
from tik_api.models.core import jsonb_dict, jsonb_list


class CandidateInvite(Base, TenantMixin, TimestampMixin):
    __tablename__ = "candidate_invites"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_invites_token"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # inv_…
    request_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"), index=True)
    channel: Mapped[str] = mapped_column(String(12))  # sms | email | telegram | bale
    contact_enc: Mapped[str] = mapped_column(Text)
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column()
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    last_sent_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(12), default="sent")  # sent|opened|accepted|declined|expired
    message_id: Mapped[str | None] = mapped_column(String(60), default=None)
    opened_at: Mapped[datetime | None] = mapped_column(default=None)


class EmploymentConfirmation(Base, TenantMixin, TimestampMixin):
    """The one-minute form for an HR contact of a previous employer (spec §3 "work history")."""

    __tablename__ = "employment_confirmations"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_confirmations_token"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # emc_…
    check_id: Mapped[str] = mapped_column(ForeignKey("checks.id"), index=True)
    contact_enc: Mapped[str] = mapped_column(Text)
    contact_hmac: Mapped[str] = mapped_column(String(64))
    contact_source: Mapped[str] = mapped_column(String(16))  # verified_domain | core_company | ops_found
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column()
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    last_sent_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(12), default="sent")  # sent | opened | responded | expired
    response: Mapped[str | None] = mapped_column(String(12), default=None)  # confirmed|corrected|denied|no_record
    confirmed_title_enc: Mapped[str | None] = mapped_column(Text, default=None)
    confirmed_period: Mapped[str | None] = mapped_column(String(40), default=None)  # 1399-07..1403-12
    confirmed_kind: Mapped[str | None] = mapped_column(String(24), default=None)
    responded_at: Mapped[datetime | None] = mapped_column(default=None)
    message_id: Mapped[str | None] = mapped_column(String(60), default=None)


class Referee(Base, TenantMixin, TimestampMixin, VersionMixin):
    """One referee of a candidate (table ``referees``: ``references`` is a reserved word)."""

    __tablename__ = "referees"
    __table_args__ = (
        UniqueConstraint("request_id", "contact_hmac", name="uq_referee_contact"),
        UniqueConstraint("token_hash", name="uq_referee_token"),
        Index("ix_referee_check", "check_id"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ref_…
    request_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"))
    check_id: Mapped[str] = mapped_column(ForeignKey("checks.id"))
    name_enc: Mapped[str] = mapped_column(Text)
    relationship: Mapped[str] = mapped_column(String(16))  # manager | peer | report | client
    company: Mapped[str | None] = mapped_column(String(200), default=None)
    period: Mapped[str | None] = mapped_column(String(40), default=None)
    contact_enc: Mapped[str | None] = mapped_column(Text, default=None)  # purged 30 days after completion
    contact_hmac: Mapped[str] = mapped_column(String(64))
    channel: Mapped[str] = mapped_column(String(12), default="sms")
    token_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    token_expires_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(12), default="invited")
    replaces_id: Mapped[str | None] = mapped_column(String(40), default=None)
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    last_sent_at: Mapped[datetime | None] = mapped_column(default=None)
    message_id: Mapped[str | None] = mapped_column(String(60), default=None)
    consented_at: Mapped[datetime | None] = mapped_column(default=None)
    opened_at: Mapped[datetime | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    fraud_flags: Mapped[list[str]] = jsonb_list()
    draft_enc: Mapped[str | None] = mapped_column(Text, default=None)
    declined_at: Mapped[datetime | None] = mapped_column(default=None)
    contact_purge_at: Mapped[datetime | None] = mapped_column(default=None)
    first_opened_device_hmac: Mapped[str | None] = mapped_column(String(64), default=None)


class QuestionnaireTemplate(Base, TimestampMixin):
    """A versioned questionnaire per role family and language; not tenant data."""

    __tablename__ = "questionnaire_templates"
    __table_args__ = (UniqueConstraint("role_family", "lang", "version", name="uq_questionnaire"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # qst_…
    role_family: Mapped[str] = mapped_column(String(24))  # general | technical | sales | client
    lang: Mapped[str] = mapped_column(String(4))
    version: Mapped[int] = mapped_column(Integer)
    questions: Mapped[list[dict[str, Any]]] = jsonb_list()
    status: Mapped[str] = mapped_column(String(12), default="active")


class ReferenceResponse(Base, TenantMixin, TimestampMixin):
    __tablename__ = "reference_responses"
    __table_args__ = (UniqueConstraint("reference_id", name="uq_response_reference"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rsp_…
    reference_id: Mapped[str] = mapped_column(ForeignKey("referees.id"))
    template_id: Mapped[str] = mapped_column(String(40))
    answers_enc: Mapped[str] = mapped_column(Text)  # the raw answers, encrypted
    redacted_enc: Mapped[str | None] = mapped_column(Text, default=None)  # what the employer may see
    redaction: Mapped[dict[str, Any]] = jsonb_dict()  # {"by": "rules|ai", "categories": [...]}
    share_summary_consent: Mapped[bool] = mapped_column(default=False)  # referee agrees to the wallet summary
    submitted_at: Mapped[datetime] = mapped_column(default=utcnow)
    device_hmac: Mapped[str | None] = mapped_column(String(64), default=None)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, default=None)
    retention_until: Mapped[datetime | None] = mapped_column(default=None)
    reviewed_text: Mapped[bool] = mapped_column(default=False)  # a person checked the free text


class ReferenceSummary(Base, TenantMixin, TimestampMixin):
    __tablename__ = "reference_summaries"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sum_…
    check_id: Mapped[str] = mapped_column(ForeignKey("checks.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(40), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12))  # ready | not_ready
    generated_by: Mapped[str] = mapped_column(String(12))  # ai | rules
    prompt_version: Mapped[str | None] = mapped_column(String(80), default=None)
    points: Mapped[list[dict[str, Any]]] = jsonb_list()  # [{"text", "citations": [{"referee","question"}]}]
    completed_count: Mapped[int] = mapped_column(Integer, default=0)
    total_count: Mapped[int] = mapped_column(Integer, default=0)


class OpsTask(Base, TenantMixin, TimestampMixin):
    """Manual work for Tik staff: degree inquiries, identity fallback review, HR contact discovery,
    document review, fraud review and disputes (spec §3 "operations")."""

    __tablename__ = "ops_tasks"
    __table_args__ = (Index("ix_ops_open", "kind", "status", "sla_due_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ops_…
    check_id: Mapped[str | None] = mapped_column(String(40), index=True, default=None)
    dispute_id: Mapped[str | None] = mapped_column(String(40), default=None)
    kind: Mapped[str] = mapped_column(String(32))
    priority: Mapped[int] = mapped_column(Integer, default=5)
    status: Mapped[str] = mapped_column(String(28), default="open")
    assignee: Mapped[str | None] = mapped_column(String(80), default=None)
    second_approver: Mapped[str | None] = mapped_column(String(80), default=None)
    needs_two_person: Mapped[bool] = mapped_column(default=False)
    notes_enc: Mapped[str | None] = mapped_column(Text, default=None)
    context: Mapped[dict[str, Any]] = jsonb_dict()  # non-personal facts the reviewer needs
    proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)  # first person's decision
    sla_due_at: Mapped[datetime | None] = mapped_column(default=None)
    closed_at: Mapped[datetime | None] = mapped_column(default=None)
    reminded_days: Mapped[list[int]] = jsonb_list()  # business-day reminders already sent


class CompanyDomain(Base, TimestampMixin):
    """An e-mail domain confirmed to belong to a company (by Core ``companies`` when it answers, or by
    Tik staff). Only these domains can confirm employment by work e-mail or receive an HR form."""

    __tablename__ = "company_domains"

    domain: Mapped[str] = mapped_column(String(120), primary_key=True)
    company_key: Mapped[str] = mapped_column(String(200), index=True)  # normalised company name
    company_name: Mapped[str] = mapped_column(String(200))
    confirmed_by: Mapped[str] = mapped_column(String(80))  # staff user id or "core_companies"
    status: Mapped[str] = mapped_column(String(12), default="active")
