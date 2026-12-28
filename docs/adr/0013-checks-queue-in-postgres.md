# 13. The checks queue is a table, and provider calls are idempotent

- Status: accepted
- Date: 2026-12-07

## Context

A retry must not charge a provider twice, and a worker crash must not lose a check (spec section 4).

## Decision

`check_jobs` is read with `FOR UPDATE SKIP LOCKED`; each provider call has an idempotency key bound to the check and the attempt; a transient error backs off exponentially for up to 72 hours (the check shows `awaiting_provider`, honestly), a definite error ends in `unable_to_verify` or a manual task; metering to Core happens when a check starts, so no consent means no cost.

## Consequences

No broker is needed for this volume and the queue is inspectable with SQL. If volumes grow it can move behind the same interface.
