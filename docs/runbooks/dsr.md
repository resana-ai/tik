# Data subject request

**Alert:** Core reports a delete or access request for Tik as unanswered, or the job failed.

- **Access:** `core.dsr.requested` (kind `access`) makes the API store a JSON export in Core `files` and answer on `POST /dsr/{id}/result`. If the answer is missing, re-run the consumer for that event id (idempotent).
- **Delete:** the consumer writes a tombstone first, then revokes credentials, ends shares and consents, deletes claims, reports, notices, referee contact and drafts, uploads and settings; an open dispute keeps its evidence with the reason recorded. Referees and HR contacts without an account are found by the keyed hash of the address in `subject.emails` and `subject.phones`. The result goes to Core with counts only.
- **Look at:** the consumer log for `dsr`, the `processed_events` row, the audit record `dsr.delete`.
- **Deadline:** deletion completes within 30 days; the consumer normally takes seconds.
