# Stuck outbox or consumer

**Alert:** the oldest unpublished outbox row is older than five minutes, or consumer lag grows.

- **Outbox:** `SELECT count(*), min(created_at) FROM outbox WHERE published_at IS NULL`. Audit rows go to Core over HTTP, product events to Kafka. If Core refuses an audit batch for an organisation that uninstalled Tik, the relay drops that record with a warning and continues; if Core or Kafka is down it retries.
- **Consumer:** events are processed in the transaction that records the CloudEvent id in `processed_events`; a failing handler is retried by redelivery. Look for the handler name in the consumer log.
- **Do:** restart the relay or consumer (stateless). Never delete outbox rows.

## Audit entries that Core refused

**Alerts:** `TikDeletionEntryRefused` (page) and `TikAuditEntryRefused` (ticket) on `tik_audit_entries_refused`, and in the log `audit_entry_refused`. Core will never take these
entries (the organisation removed the product or was closed, or the entry is malformed). They keep their
content and a mark in `outbox`, and hold up nothing. `kind="deletion"` is about erased data: treat it the same
day, because the proof of a deletion is missing in the organisation's audit log.

```sql
SELECT id, refused, created_at, convert_from(payload, 'UTF8')::json->'data'->>'action' AS action
FROM outbox WHERE refused IS NOT NULL ORDER BY created_at;
-- send one again after its cause is repaired
UPDATE outbox SET refused = NULL, published_at = NULL WHERE id = 'evt_...';
```

**Alert:** `TikOutboxWaiting` (page): `tik_outbox_oldest_waiting_seconds` is above 300 seconds, so the relay is not running, or cannot reach Kafka or Core.

**Alert:** `TikOutboxMeasureMissing` (ticket): these measures have been gone for 15 minutes, so the alerts above are blind. Is the API
up, can monitoring reach its `/metrics`, and does its log say `outbox_state_unknown` (no database)?
