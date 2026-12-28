# 6. An in-process Core stand-in and a mock sign-in for tests and the e2e profile

- Status: accepted
- Date: 2026-12-07

## Context

The suites must run in CI with no Core, and the Playwright journeys need people to sign in. Core v2 is the only authorization server and the only provider of codes, messages, files and documents.

## Decision

`Platform` is one interface. `HttpPlatform` talks to Core; `FakePlatform` answers in process and records every call (the one-time code is always 123456). The e2e profile (`deploy/dev/dev_api.py`) runs the real API with the stand-in and mounts a mock OIDC provider (`deploy/dev/mock_oidc.py`) that issues real RS256 tokens, so the API verifies them as it verifies Core's. Neither is part of a product image. The live run uses the real Core.

## Consequences

CI runs the whole journey without Core. The stand-in is only as true as its tests: `apps/api/tests/unit/test_manifest.py` holds the real client to Core's own route and scope table, and `scripts/live_journey.py` exercises the real Core.
