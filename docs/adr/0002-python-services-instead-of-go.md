# 2. Python 3.14 and FastAPI for every service, not Go

- Status: accepted
- Date: 2026-12-07

## Context

The spec's service table names Go for `tik-api` and `tik-checks`. The engineering handbook, which is the contract of every Resana repository, overrides the spec's language column: every backend service and worker is Python 3.14 with FastAPI, so that shared tooling, observability and the Helm chart on `resana-service` apply unchanged.

## Decision

`tik-api` and `tik-checks` are Python (uv workspace, `tik_api`, `tik_checks`, `tik_common`). The behaviour in the spec is kept: the checks queue is a Postgres table read with `FOR UPDATE SKIP LOCKED`, provider calls are idempotent per check and attempt, and the credential and reference modules live inside the API and the worker as the spec says.

## Consequences

One language and one toolchain across the product and the stack. The CPU-bound parts (signing, name matching) are small; none needs Go's concurrency model. A reviewer reading the spec should treat `Go` there as `Python`.
