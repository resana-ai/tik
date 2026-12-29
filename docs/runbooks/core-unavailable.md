# Core unavailable

**Alert:** calls to `/platform/v1` fail or time out; one-time codes, messages, files and authorisation checks fail.

- Tik fails closed: no code means no consent, no step-up, no share; no authorisation answer means no report is shown. The pages say so plainly and nothing is changed.
- Queued work is kept: outbox rows wait, checks needing a document wait in `queued`, reminders are re-evaluated on the next run.
- **Do:** confirm Core's health and its product manifest (`GET /platform/v1/products/tik`); if Core was reloaded, the manifest must still be loaded and Tik installed for the organisations affected (`403 org_not_installed` otherwise).
