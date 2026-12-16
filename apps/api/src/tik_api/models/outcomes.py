"""What a request produces: reports (versioned), disputes and notices before a negative decision."""

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tik_api.db import Base, TenantMixin, TimestampMixin
from tik_api.models.core import jsonb_list


class Report(Base, TenantMixin, TimestampMixin):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("request_id", "version", name="uq_report_version"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rpt_…
    request_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(24))  # initial | dispute_resolved | summary_added | notice_added
    final: Mapped[bool] = mapped_column(default=True)  # every check reached a final state
    sections: Mapped[list[dict[str, Any]]] = jsonb_list()  # employer view; never a code, birth date or photo
    candidate_sections: Mapped[list[dict[str, Any]]] = jsonb_list()  # candidate copy: no referee answers
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)  # references, with citations
    subject: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, default=None
    )  # names as verified (or as typed), at this version
    candidate_notes: Mapped[list[dict[str, Any]]] = jsonb_list()  # explanations the candidate attached
    disputes_open: Mapped[int] = mapped_column(Integer, default=0)
    file_key: Mapped[str | None] = mapped_column(String(60), default=None)  # Core file id of the PDF
    render_job_id: Mapped[str | None] = mapped_column(String(60), default=None)
    delivered_at: Mapped[datetime | None] = mapped_column(default=None)
    candidate_copy_at: Mapped[datetime | None] = mapped_column(default=None)
    retention_until: Mapped[datetime | None] = mapped_column(default=None)


class Dispute(Base, TenantMixin, TimestampMixin):
    __tablename__ = "disputes"
    __table_args__ = (Index("ix_disputes_open", "status", "sla_due_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # dsp_…
    check_id: Mapped[str] = mapped_column(ForeignKey("checks.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(40), index=True)
    subject_id: Mapped[str] = mapped_column(String(40), index=True)
    reason_enc: Mapped[str] = mapped_column(Text)
    evidence_file_ids: Mapped[list[str]] = jsonb_list()
    status: Mapped[str] = mapped_column(String(16), default="open")
    resolution: Mapped[str | None] = mapped_column(String(24), default=None)  # corrected | confirmed
    resolution_note_enc: Mapped[str | None] = mapped_column(Text, default=None)
    sla_due_at: Mapped[datetime] = mapped_column()
    sla_alerted_at: Mapped[datetime | None] = mapped_column(default=None)
    closed_at: Mapped[datetime | None] = mapped_column(default=None)
    purge_at: Mapped[datetime | None] = mapped_column(default=None)


class CandidateNotice(Base, TenantMixin, TimestampMixin):
    """Notice before a negative decision, with at least five business days to explain."""

    __tablename__ = "candidate_notices"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ntc_…
    request_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"), index=True)
    check_ids: Mapped[list[str]] = jsonb_list()
    sent_by: Mapped[str] = mapped_column(String(80))
    sent_at: Mapped[datetime] = mapped_column()
    response_due_at: Mapped[datetime] = mapped_column()
    candidate_response_enc: Mapped[str | None] = mapped_column(Text, default=None)
    responded_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(12), default="sent")  # sent | responded | lapsed
    token_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    alerted_at: Mapped[datetime | None] = mapped_column(default=None)
