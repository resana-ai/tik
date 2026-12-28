# Architecture decision records

Each decision that shapes Tik, and each deviation from the product specification, with its reason. Format: context, decision, consequences ([1](0001-record-architecture-decisions.md)).

- [0001](0001-record-architecture-decisions.md) Record architecture decisions
- [0002](0002-python-services-instead-of-go.md) Python 3.14 and FastAPI for every service, not Go
- [0003](0003-one-schema-with-row-level-security.md) One schema, Row-Level Security on tenant_id, consent enforced by the database
- [0004](0004-sandbox-providers-are-labelled.md) Sandbox providers are built in, labelled, and never production
- [0005](0005-verifiable-credentials-sd-jwt-did-web.md) Credentials are SD-JWT VC, issuer did:web, revocation by Bitstring Status List
- [0006](0006-in-process-core-stand-in-and-mock-sign-in.md) An in-process Core stand-in and a mock sign-in for tests and the e2e profile
- [0007](0007-portal-without-javascript.md) The portal is server-rendered; two-step forms keep state in a signed cookie
- [0008](0008-persian-first-locale-and-deterministic-name-matching.md) Persian first, and a name match is deterministic
- [0009](0009-minimal-retention.md) Keep as little as possible, and delete on a timer
- [0010](0010-two-person-rule-for-negative-results.md) A second person for negative results, identity fallback and disputes
- [0011](0011-run-on-resana-core-v2.md) Run on Resana Core v2: a manifest, delegated tokens, audit through Core, tombstones
- [0012](0012-ai-only-through-core-with-rule-based-fallbacks.md) AI only through Core, never in a result, always with a rule-based path
- [0013](0013-checks-queue-in-postgres.md) The checks queue is a table, and provider calls are idempotent
- [0014](0014-thin-events-and-external-ref.md) Thin events, and the caller's reference comes back on every one
- [0015](0015-degrees-without-a-registry.md) Degrees: document review and a signed inquiry, not a simulated registry
