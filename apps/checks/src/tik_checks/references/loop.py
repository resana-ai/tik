"""The references loop: poll the API for answers to process and for checks that need a summary."""

import structlog

from tik_checks.api import ApiError, InternalApi
from tik_checks.core import Core
from tik_checks.references import process

log = structlog.get_logger()


class ReferencesLoop:
    def __init__(self, api: InternalApi, core: Core) -> None:
        self.api, self.core = api, core

    async def run_once(self) -> int:
        handled = 0
        for work in await self.api.pending_references():
            redacted, how = await process.redact_answers(self.core, work)
            flags = process.flags_for(work)
            await self.api.reference_result(
                work["reference_id"],
                {
                    "redacted_answers": redacted,
                    "redaction": how,
                    "fraud_flags": flags,
                    "generated_by": "ai" if "ai" in how["by"] else "rules",
                },
            )
            handled += 1
        for due in await self.api.summaries_due():
            try:
                check = await self.api.check_references(due["check_id"])
                body = await process.summarize(self.core, check, due.get("role_title"))
                await self.api.check_summary(due["check_id"], body)
                handled += 1
            except ApiError as exc:
                log.warning("summary_not_posted", check_id=due["check_id"], status=exc.status)
        return handled
