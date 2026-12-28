# 14. Thin events, and the caller's reference comes back on every one

- Status: accepted
- Date: 2026-12-07

## Context

Kadr, Niroo, Pazira and Fori correlate their own records with Tik's by a reference they give (`external_ref`). Events travel across the stack and into customers' webhooks.

## Decision

Events carry ids, statuses and counts, never a result, a name, a contact or an answer. `external_ref` is unique per tenant on a request, is echoed in the API and the MCP tool answer, and is on every `tik.request.*`, `tik.check.*`, `tik.reference.*` and `tik.report.*` event. A consumer reads details through the API with its own permission. A wallet event (`tik.credential.*`) belongs to tenant `personal` and is never in a webhook.

## Consequences

Correlation is cheap and a leak through the bus is not possible by construction. Consumers need an API call for details, which is the point.
