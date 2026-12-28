# 11. Run on Resana Core v2: a manifest, delegated tokens, audit through Core, tombstones

- Status: accepted
- Date: 2026-12-17

## Context

The live stack moved from the earlier Core to Core v2, which derives clients, scopes, event routing, MCP tool classes, plans and quotas from a product manifest, mints RFC 8693 delegated tokens for MCP, keeps the audit hash chain itself and sends `core.user.deleted` with the contract that a product must keep a tombstone.

## Decision

`deploy/resana/product.yaml` is the authority and Core loads it; registration at start-up is off. The API accepts a person token (audience `resana` or `tik`), a service token and Core's exchanged token (the person as `sub`, `act` naming the gateway, the run and the agent; the run id is recorded in every audit record). Audit records are posted to Core's `POST /audit` by the relay. Events follow Core's event contract (whole CloudEvent, `tenantid` required, an example per type) and are checked by Core's checker. `core.user.deleted` writes a tombstone before erasing, and a later event can never rebuild the person; `core.dsr.requested` also finds referees and HR contacts without an account by the keyed hash of the address Core names. A test holds the manifest's `core.*` scopes to Core's route table so the service client has exactly what it calls.

## Consequences

The same code runs on either Core behind one client interface; only the client and the manifest differ. Where Core v2 lacks something Tik's spec needs, the feature stays behind a setting and the request is written in `docs/integration-requests.md`.
