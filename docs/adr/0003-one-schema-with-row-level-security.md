# 3. One schema, Row-Level Security on tenant_id, consent enforced by the database

- Status: accepted
- Date: 2026-12-07

## Context

Tik holds identity-adjacent data for employers (tenants) and for people with no employer (tenant `personal`). A bug in a query must not leak one tenant's reports to another, and no check may ever run without consent (spec section 5).

## Decision

All tenant tables carry `tenant_id` with `ENABLE` and `FORCE ROW LEVEL SECURITY`; the application connects as a non-superuser, non-`BYPASSRLS` role, so the policies apply to it. Each request sets `app.tenant_id` in its transaction. Public packages are tenant `platform`, readable by all. `check_jobs` has a foreign key to `check_consents` and a trigger that refuses a revoked consent or one that does not cover the check; revoking consent cancels the queued jobs in the same transaction. System jobs that must see everything use an explicit bypass setting inside a system session.

## Consequences

Isolation does not depend on every query remembering a filter. The cost is the discipline of choosing a session kind (tenant, personal, system) in every service function, and tests that run against a real Postgres as the restricted role; the integration suite does.
