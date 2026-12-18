"""Daily scan for personal data where it must not be: plaintext national codes, mobile numbers and
card numbers in text and JSON columns and in published events (spec §4, §11 "automatic scanner")."""

from tik_api.jobs import main
from tik_api.pii_scan import scan_database


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    findings = await scan_database(session)
    return {"findings": len(findings), "tables": sorted({f.table for f in findings})}


if __name__ == "__main__":
    main("pii_scan", job)
