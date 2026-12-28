# First session with Tik

Request a specific check, collect consent and share only the selected evidence. [Open the interactive guide](explore.html) from a checkout in your browser, or follow the workflow below against a private development environment.

## Install the locked dependencies

Run these commands in the repository root. Use Python 3.14 with `uv`, Node.js 24 and pnpm 12.14.0, GNU Make and Docker Compose with Watch support. Use a clean environment, synthetic people and private development storage. Keep live delivery destinations and provider credentials out of the demo.

```sh
make install
```

[The install target](../Makefile) resolves this repository's Python workspace with `uv sync --locked --all-packages` and its JavaScript workspace with `pnpm install --frozen-lockfile`. The [Python manifest](../pyproject.toml) and [Node manifest](../package.json) specify the toolchain. Reserve the ports below or run just one product stack at a time.

## Run the two interfaces

```sh
make dev
```

[Development Compose](../compose.yaml) brings up PostgreSQL, Valkey, Redpanda, the migration job, API, checks worker, relay, consumer, scheduler and both web applications. It reads the dedicated development settings from `.env.dev`. The development sign-in offers fictional personas. Verification providers return labeled sandbox results. See [provider behavior](adr/0004-sandbox-providers-are-labelled.md) before interpreting a report.

| Address                        | Purpose                                                  |
| ------------------------------ | -------------------------------------------------------- |
| `http://localhost:3900`        | Employer requests, personal wallet and verification page |
| `http://localhost:3910`        | Private invitation links, consent and referee forms      |
| `http://localhost:8900/readyz` | API readiness                                            |

## Trace a request

```mermaid
sequenceDiagram
    participant H as Recruiter
    participant T as Tik API
    participant P as Applicant portal
    participant W as Checks worker
    participant D as Scoped report
    H->>T: Request a defined set of checks
    T-->>P: Private invitation
    P->>T: Record each consent or refusal
    T->>W: Queue approved checks
    W-->>T: Return source and outcome
    T->>D: Publish a report version
    H->>D: Read with report permission
```

1. Sign in as a recruiter in a private workspace. Choose a package and review its checks, intended readers and retention period. Use a test recipient only.
2. Open the development invitation in a second browser context. Review each check separately. Approve one and decline another. The applicant makes that decision personally. The employer and assistant cannot consent on the applicant's behalf.
3. Return to the request timeline. Compare the accepted scope with the work that progressed. A missing source or unanswered referee can leave a check unresolved. Check the evidence label before sharing any outcome.
4. If the fixture issues a credential, open the wallet and inspect the fields available for sharing. Distinguish a wallet share from granting a new reader access to an employer report.

## Check the assistant and workers

In a connected workspace, ask the assistant to show requests awaiting a response. `tik.list_verification_requests` reads the caller's permitted rows. Inspect the selected request and timeline before proposing follow-up. Sharing a filter cannot expand another recruiter's permissions.

If a request stops moving, check consent first, then [the checks worker](runbooks/checks-stuck.md) and the event consumer. Reopening a private link in a signed-out browser requires the intended identity. Keep links and uploaded documents out of tickets and logs.

## Verify and stop

In a second terminal, check the API readiness endpoint and open the product reference. The first request checks service readiness. The second checks the public documentation route.

```sh
curl -fsS http://localhost:8900/readyz
curl -fsS http://localhost:3900/reference/index.html -o /dev/null
```

Stop the foreground Watch session with Ctrl+C. To stop any remaining Compose services while retaining data, use `docker compose stop`. The Makefile's `make down` removes development volumes. Keep that reset separate from a normal stop.

## Connect to Resana

For a separately managed instance, follow [external Core](external-core.md). Register [the product manifest](../deploy/resana/product.yaml), set the service origins, provision the declared client and check the user's organization and scopes. Use [the configuration table](configuration.md) for environment variables. [Assistant actions](agent-actions.md) maps tools to HTTP operations and approval rules. Browse the [OpenAPI contract](../contracts/openapi/tik.openapi.json) for request and response shapes.

The [saved views guide](request-views.md) explains which filters can be shared with a colleague. [Runbooks](runbooks/README.md) cover recovery and service health.
