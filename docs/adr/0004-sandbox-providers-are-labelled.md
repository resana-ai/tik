# 4. Sandbox providers are built in, labelled, and never production

- Status: accepted
- Date: 2026-12-07

## Context

There is no licensed identity provider, no university API and no registry in the development environment. A demo still has to run the whole flow, and a test result must never be mistaken for a registry answer (spec section 10).

## Decision

The checks worker has built-in `sandbox-*` adapters that answer from known test inputs. Every result they produce carries `environment: sandbox`; the report, the credential, the share and the verify page show a visible test-data label, and a sandbox credential never reaches a profile tick or a real wallet. `TIK_ALLOW_SANDBOX_PROVIDERS` is refused in production. Real providers plug in through the `http_json` adapter and a JSON list in `TIK_CHECKS_PROVIDERS`, at least two per kind for failover, with a circuit breaker and cost accounting.

## Consequences

The product demonstrates every flow honestly. A registry that does not exist is never simulated as real; the unit and integration tests assert the labels survive from the worker to the public page.
