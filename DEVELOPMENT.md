# Developing Tik

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## About Tik

Tik supports Iranian identity documents, degrees, references and employment history. A person can keep verified credentials and share selected fields with future employers. Each request records its source and purpose.

- **The person consents to every check, one by one**, in a page that says what is checked, against which source, who
  sees the result and for how long. They can withdraw at any time, and are told honestly that what an employer already
  saw cannot be taken back.
- **Results carry their source, their method and how sure Tik is** (`self_declared`, `document_reviewed`,
  `source_verified`). There is no overall score and no hire or do-not-hire advice. A closed company or an unanswered
  university is `unable_to_verify`, a neutral result with an explanation, never a negative one.
- **The wallet holds W3C verifiable credentials** (SD-JWT VC, issuer `did:web`, Bitstring Status List). A person shares
  chosen fields with an organisation or a link; the national code, date of birth and photo can never be chosen. A
  verifier anywhere checks the signature and the revocation status with any SD-JWT VC library, without trusting Tik's page.
- **Tik keeps as little as it can.** The national code is replaced by a keyed hash when the check ends (72 hours at most),
  the card photo is deleted within 24 hours, a provider's raw answer is never stored, and events carry ids only.

Who it is for: a professional or freelancer who wants to be verified once; an HR team that needs a defensible pre-hire
check; a referee or an HR contact at a previous employer, who answer a five-minute mobile form without an account.

Tik stands on its own with a Resana account. With the rest of the hire stack it adds a verification step to Kadr and
Niroo pipelines, a "verify before day one" action to Pazira and an hourly-hire check to Fori, all through Core.

## What it does

| For                             | What they do                                                                                                                                                                                                                                                                                                    | Where                          |
| ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------ |
| Candidate or professional       | Verify identity (licensed mobile and national-code match + one-time code + card photo, or the two-person fallback for a SIM in another name); add a degree, a job, a certificate or referees; consent per check; read their own copy of a report; explain before a negative decision; dispute a result          | `tik-web` wallet, `tik-portal` |
| Wallet owner                    | See credentials, choose what each shows on their Resana profile, export an SD-JWT VC, build a selective share (fields, audience, 7/30/90 days, a fresh code), see views, revoke at once                                                                                                                         | `tik-web` `/wallet`            |
| Verifier or client              | Open a share link: issuer, assurance level, dates and revocation status, readable without JavaScript, in Persian or English; or paste a VC or a presentation to check it                                                                                                                                        | `tik-web` `/v/…`, `/verify`    |
| Employer                        | [Order a package](docs/request-views.md#use-an-organisation-package) for a candidate (identity, degree, work history, references) with a purpose and your own reference; follow it; read a versioned report (web and print); notify before a negative decision; manage packages, members, webhooks and policies | `tik-web`                      |
| Hiring team                     | [Pin a request view and share its filters](docs/request-views.md). Reopening a pin loads fresh results, scoped to your account and organisation.                                                                                                                                                                | `tik-web` `/requests`          |
| Referee                         | Answer an 8-12 question mobile form (scale plus a behavioural example), save and continue, or decline in one tap with no consequence for the candidate                                                                                                                                                          | `tik-portal` `/r/…`            |
| HR of a previous employer       | Confirm or correct title, period and kind of work in a minute; nothing about performance, pay or why they left                                                                                                                                                                                                  | `tik-portal` `/e/…`            |
| Tik staff                       | A queue of manual work (university inquiries, identity fallback, HR contact discovery, fraud signals, disputes) with a two-person rule for negative results; provider health                                                                                                                                    | `tik-web` `/console`           |
| An agent (Copilot, Kadr, Niroo) | `request_verification` (outward, needs approval), `get_verification_report`, `list_my_credentials`, `share_credential` (always waits for the person's code), `list_verification_packages`, `revoke_share`                                                                                                       | MCP through Core's gateway     |

What Tik will not do: criminal records, credit, social media, military status, family, marital status or health; a trust
score; a hire recommendation; any check without the person's consent or a referee contact without the referee's.
Test data is labelled as test data everywhere, and a sandbox result is never shown as a registry result.

## How it fits the stack

```mermaid
flowchart LR
  subgraph USERS["People"]
    P["Candidates and professionals"]
    E["Employers and HR"]
    R["Referees and HR contacts<br/>(no account)"]
    V["Verifiers and clients"]
  end
  subgraph TIK["Tik (namespace tik)"]
    WEB["tik-web :3900<br/>panel, wallet, verify page"]
    PORTAL["tik-portal :3910<br/>consent, details, referees, HR"]
    API["tik-api :8900<br/>REST /v1, MCP /mcp/, did:web<br/>credentials module"]
    CHK["tik-checks<br/>provider adapters, references"]
    REL["relay, consumer, scheduler"]
    PG[("Postgres<br/>row-level security,<br/>field encryption")]
  end
  subgraph CORE["Resana Core v2"]
    PAPI["/platform/v1<br/>otp, grants, messages, files,<br/>documents, ai, billing, audit, authz"]
    GW["MCP gateway /mcp"]
    BUS[["Kafka"]]
  end
  subgraph EXT["Outside (licensed or official only)"]
    KYC["Licensed identity providers"]
    EDU["Universities"]
    ISS["Certificate issuers"]
  end
  P --> WEB & PORTAL
  E --> WEB
  R --> PORTAL
  V --> WEB
  WEB & PORTAL --> API
  API --> PG
  CHK -->|"/internal/v1 (check jobs, results)"| API
  CHK --> KYC & EDU & ISS
  CHK --> PAPI
  API --> PAPI
  REL --> BUS
  BUS --> REL
  GW -->|"delegated token"| API
```

- **Core v2 is the only authorization server.** People sign in with Resana (a BFF authorization-code flow with PKCE;
  the token stays in an httpOnly cookie). The API and the worker call `/platform/v1` with the `tik` service client.
- **Products never call each other.** They meet through Core's MCP gateway (as the person or Copilot), Core's hub and
  events. Every request and every event carries the caller's `external_ref` unchanged.
- **Everything Tik needs from Core sits behind one interface** (`apps/api/src/tik_api/platform/`): an HTTP client for
  the real Core and an in-process stand-in for tests and the e2e profile ([ADR 0006](docs/adr/0006-in-process-core-stand-in-and-mock-sign-in.md)).

| Service      | App                  | Role                                                                                                                     |
| ------------ | -------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `tik-web`    | `apps/web`           | Next.js 16: employer panel, wallet, public verify pages, staff console, Copilot launcher                                 |
| `tik-portal` | `apps/portal`        | Next.js 16, server-rendered, almost no client script: candidate consent and details, referee and HR forms                |
| `tik-api`    | `apps/api`           | FastAPI: REST `/v1`, MCP `/mcp/`, credentials (issuer, shares, status lists), outbox, consumers, jobs                    |
| `tik-checks` | `apps/checks`        | Worker: provider adapters, name matching, document and employment flows, referee processing                              |
| `tik_common` | `packages/py-common` | National code and phone rules, Persian text and Jalali dates, name matching and transliteration, SD-JWT VC, status lists |

The services of the spec that are modules of another service (`tik-credentials` in `tik-api`, `tik-references` in
`tik-checks`) have no app of their own, as the spec says.

## Run it

Use Python 3.14 with `uv`, Node.js 24 and pnpm 12.14.0. Docker is needed for the Compose environment and integration suite. See [installation](docs/getting-started.md) for the development identity service and a two-person exercise.

```bash
make install                      # uv sync and pnpm install from the lockfiles
make test-unit                    # fast: no Docker
make test-integration             # the API against a real PostgreSQL 18 (Testcontainers)
```

**On your own: the e2e profile** (no Core needed). It runs the real API and routes with an in-process stand-in for
Core and a mock "Sign in with Resana" (one button per person of the demo company):

```bash
export TIK_DATABASE_URL=postgresql+asyncpg://tik:tik@localhost:5432/tik   # an empty database
scripts/e2e-up.sh                  # migrates, then starts API :8900, worker, panel :3900, portal :3910
pnpm --filter web e2e              # the Playwright suites against it
scripts/e2e-down.sh
```

**With compose:** `make dev` starts the whole product, its data and the mock sign-in (see `compose.yaml`).

**On the shared Resana stack (Core v2, Kafka, Mailpit).** Tik registers through its manifest, not at start-up:
`deploy/resana/product.yaml` is the authority and Core loads it. The API needs `TIK_PLATFORM_MODE=http`,
`TIK_PLATFORM_CLIENT_ID=tik` with its secret, and the issuer and JWKS of Core. After Core has loaded the manifest the
candidate flow, the employer flow and the MCP tools work end to end:

```bash
uv run python scripts/live_journey.py     # sign-in through Core, request, consent, identity check, report, events
```

Every variable is documented in [docs/configuration.md](docs/configuration.md) (generated, checked in CI).

## API, MCP and events

REST `/v1` (OpenAPI 3.1 in [contracts/openapi/](contracts/openapi/)): RFC 9457 problems with
`type` `https://tik.resana.ai/problems/<slug>`, cursor pagination (`limit` up to 100), `Idempotency-Key` on creates,
`ETag` and `If-Match` on edits, `RateLimit-*` headers, ULID ids with a prefix (`vrq_`, `chk_`, `ref_`, `rpt_`,
`dsp_`, `vc_`, `shr_`, `pkg_`), RFC 3339 times, money in integer rials. The issuer document is served at
`/.well-known/did.json`.

| Area            | Routes (examples)                                                                                                     | Who                                                       |
| --------------- | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| Packages        | `GET /v1/packages`, `POST /v1/org/packages`                                                                           | public; org admin                                         |
| Requests        | `POST /v1/verification-requests`, `…/{id}/report`, `…/cancel`, `…/remind`, `…/candidate-notices`                      | recruiter; reader                                         |
| Candidate       | `GET /v1/candidate-invites/{token}`, `POST /v1/consents`, `…/checks/{id}/inputs`, `…/references`, `POST /v1/disputes` | invite token or the person, with a fresh code for consent |
| Self checks     | `POST /v1/identity-checks`, `POST /v1/self-checks`, `GET /v1/universities`, `GET /v1/transliterations`                | the person                                                |
| Referees and HR | `GET/POST /v1/reference-invites/{token}…`, `GET/POST /v1/employment-confirmations/{token}…`                           | link token plus code, no account                          |
| Wallet          | `GET /v1/me/credentials`, `…/export`, `POST /v1/shares`, `GET /v1/shares/{id}/presentation`                           | the person; audience                                      |
| Verify          | `POST /v1/credentials/verify`, `GET /v1/status-lists/{id}`, `GET /.well-known/did.json`                               | public                                                    |
| Organisation    | `GET/PATCH /v1/org/settings`, `GET /v1/org/usage`, webhooks                                                           | admin                                                     |
| Staff           | `GET /v1/ops/tasks`, `POST /v1/ops/tasks/{id}/decisions` (two-person), providers, consent texts                       | staff scope `tik.ops:write`                               |

Scopes are `tik.<resource>:<read|write>` (`tik.requests:write`, `tik.reports:read`, `tik.consents:write`, …); the organisation
comes in `X-Resana-Org` and Core checks the caller’s role. Tik serves MCP at `/mcp/`. Core publishes these
tools as `tik.<tool>`. See the [complete action list](docs/agent-actions.md) for access and approval requirements.

| Tool                          | Class   | Scope                  | Notes                                                                                                                      |
| ----------------------------- | ------- | ---------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `list_verification_packages`  | read    | `tik.packages:read`    | packages, prices, SLA                                                                                                      |
| `search_records`              | read    | `tik.requests:read`    | requests by candidate, role or reference, for the search over all products; never a result                                 |
| `get_verification_report`     | read    | `tik.reports:read`     | before it is ready: status per check; never a national code, birth date or photo                                           |
| `list_my_credentials`         | read    | `tik.credentials:read` | no claim values                                                                                                            |
| `revoke_share`                | write   | `tik.shares:write`     | idempotent; only reduces access                                                                                            |
| `request_verification`        | outward | `tik.requests:write`   | answers `pending_approval` until a person approves; sends only a consent invitation; echoes `external_ref`                 |
| `share_credential`            | outward | `tik.shares:write`     | always `pending_approval`: the person confirms the exact fields, audience and expiry with a one-time code                  |
| `cancel_verification_request` | outward | `tik.requests:write`   | After approval the receipt shows the request ID, status and page link. A separate authorized read opens candidate details. |

Events are thin CloudEvents on Kafka (one topic per `tik.<entity>`), with JSON Schemas of the whole event in
[contracts/events/](contracts/events/) (checked by Core's own checker):

| Event                                | `data` (ids and statuses only)                                                               | Used by                             |
| ------------------------------------ | -------------------------------------------------------------------------------------------- | ----------------------------------- |
| `tik.request.status_changed`         | `request_id`, `tenant_id`, `external_ref?`, `status`, `consented_checks`, `total_checks`     | Kadr, Niroo, Pazira, Fori, webhooks |
| `tik.check.completed`                | `check_id`, `request_id`, `tenant_id?`, `type`, `external_ref?`, `completed_at`              | credentials, Kadr, Niroo            |
| `tik.reference.completed`            | `reference_id`, `request_id`, `tenant_id`, `external_ref?`, `completed_count`, `total_count` | Kadr, Niroo, webhooks               |
| `tik.report.ready`                   | `report_id`, `request_id`, `tenant_id`, `external_ref?`, `version`, `reason`                 | Kadr, Niroo, webhooks               |
| `tik.credential.issued` / `.revoked` | `credential_id`, `user_id`, `type`, `assurance_level`, `visibility`, `expires_at?`           | Core profiles (the tick), Vitrin    |

Consumed: `core.consent.revoked`, `core.dsr.requested`, `core.user.deleted` (with a tombstone), `core.org.closed`,
`core.member.removed`, `core.message.failed`, `core.file.scanned`, `core.document.parsed`, `core.document.rendered`,
`core.entitlement.changed`, `core.product.installed|uninstalled`; all idempotent on the CloudEvent id.

## Configuration

`TIK_*` for the API, `TIK_CHECKS_*` for the worker and a few variables for the two web apps; nothing else configures a
service. The table is generated from the code: [docs/configuration.md](docs/configuration.md). Production refuses the
sandbox providers, the e-mail OTP fallback, switched-off rate limits and a missing issuer key.

## Tests

| Suite                 | What                                                                                                                                                                                                  | Run                                          |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| Unit                  | national code, phone, Jalali, names and transliteration (500-pair accuracy), redaction, fraud signals, SD-JWT VC, status lists, security claims, manifest against Core's route table, event contracts | `make test-unit`                             |
| Integration           | the API against PostgreSQL 18 with row-level security enforced: consent, identity, employer flow, references, wallet and shares, lifecycle, DSR, tombstones, retention                                | `make test-integration`                      |
| Web unit              | Vitest (jsdom) for the libraries and components of both apps                                                                                                                                          | `pnpm -r test`                               |
| E2E and accessibility | Playwright on desktop and mobile, in Persian and English, with axe on the key pages                                                                                                                   | `pnpm --filter web e2e`                      |
| Private Core          | `scripts/live_journey.py` in an isolated workspace                                                                                                                                                    | Sign-in, request, consent, report and events |

## Security and privacy

The threat model is [docs/threat-model.md](docs/threat-model.md); the decisions are in [docs/adr/](docs/adr/); the
runbooks (issuer key compromise, provider outage, PII leak, DSR, stuck checks) are in [docs/runbooks/](docs/runbooks/).

- Row-Level Security on `tenant_id`, forced for the app role; a check job exists only for a check with an active consent
  (foreign key plus a trigger); revoking consent cancels queued jobs in the same transaction.
- Sensitive fields are encrypted per tenant; the national code is replaced by a keyed hash after the check;
  the keys of the issuer live outside the database; secrets are never committed (gitleaks in CI).
- No personal data in logs, events, reports or errors; a daily scan looks for national-code, mobile and card patterns.
- No model is called directly: AI goes through Core, and every AI use has a rule-based path that says it is not a model.

## Repository

```
apps/api  apps/checks  apps/web  apps/portal      the four services
packages/py-common  packages/ui  packages/ts-config   shared code (@resana/ui is the design system)
contracts/openapi  contracts/events               what other products and verifiers rely on
deploy/resana/product.yaml                        the manifest Core v2 loads
deploy/helm  deploy/docker  deploy/dev            Helm chart on resana-service, Dockerfiles, e2e profile
docs  prompts  load  scripts  ecosystem  brand
```

Conventional Commits; releases by release-please; Renovate keeps dependencies current. Proprietary, © 2026 Resana AI.
