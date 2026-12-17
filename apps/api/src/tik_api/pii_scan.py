"""Find personal data in the clear. Used by the daily job and by the tests that prove the checklist
item «after a check ends, no national code in the database, events or reports»."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tik_common.national_id import has_valid_check_digit

NATIONAL = re.compile(r"(?<!\d)\d{10}(?!\d)")
MOBILE = re.compile(r"(?<!\d)(?:\+98|0098|0)9\d{9}(?!\d)")
CARD = re.compile(r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)")
SKIP_TABLES = frozenset({"alembic_version", "rate_counters"})
SKIP_COLUMNS = frozenset(
    {
        "id",
        "token_hash",
        "contact_hmac",
        "national_id_hmac",
        "mobile_hmac",
        "idempotency_key",
        "snapshot_sig",
        "claims_digest",
        "issued_jwt",
        "kid",
    }
)


@dataclass(frozen=True, slots=True)
class Finding:
    table: str
    column: str
    kind: str


def scan_text(value: str) -> list[str]:
    """Kinds of personal data found in a string (a ten-digit run counts only if its check digit holds)."""
    kinds: list[str] = []
    if any(has_valid_check_digit(m.group(0)) for m in NATIONAL.finditer(value)):
        kinds.append("national_id")
    if MOBILE.search(value):
        kinds.append("mobile")
    if CARD.search(value):
        kinds.append("card_number")
    return kinds


async def scan_database(session: AsyncSession) -> list[Finding]:
    """Every text and JSON column of every table, and the bytes of every outbox payload."""
    findings: list[Finding] = []
    columns = (
        await session.execute(
            text(
                "SELECT table_name, column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND data_type IN ('text', 'character varying', 'jsonb', 'json', 'bytea')"
            )
        )
    ).all()
    for table, column, data_type in columns:
        if table in SKIP_TABLES or column in SKIP_COLUMNS or column.endswith(("_enc", "_hmac", "_hash", "_sig")):
            continue
        if data_type == "bytea" and not (table == "outbox" and column == "payload"):
            continue  # binary columns hold status-list bits, not text; published events are scanned
        expr = f"convert_from(\"{column}\", 'UTF8')" if data_type == "bytea" else f'"{column}"::text'
        rows: Sequence[Any] = (
            (await session.execute(text(f'SELECT {expr} FROM "{table}" WHERE "{column}" IS NOT NULL')))  # noqa: S608 - names come from information_schema
            .scalars()
            .all()
        )
        for value in rows:
            for kind in scan_text(str(value)):
                findings.append(Finding(table, column, kind))
    return findings
