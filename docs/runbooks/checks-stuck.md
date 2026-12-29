# Checks not progressing

**Alert:** the oldest `queued` or `in_progress` check is older than the SLA, or the queue length grows.

- **Is the worker alive?** `tik-checks` readiness and the `check_jobs` table: `locked` rows with an old `locked_at` mean a worker died; they return to `queued` after the lock timeout.
- **Is it waiting for a person?** `manual_review` and `OpsTask` queues in the console; the SLA timer warns on overdue tasks.
- **Is it waiting for the candidate?** `awaiting_input` and reminders; the invite expiry job closes unanswered requests after 7 days with no cost.
- **Is Core slow?** Document parsing waits in `queued` rather than guess; see [Core unavailable](core-unavailable.md).
