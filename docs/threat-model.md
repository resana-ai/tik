# Threat model

Tik holds the data that is most expensive to lose in this stack: identity documents, national codes, employment
history and what people said about each other. The model below follows STRIDE per trust boundary, names the controls
that exist in the code and the tests that exercise them, and lists what is not covered.

## Assets

| Asset                                    | Why it matters                          | Where it lives                                                                        | Control                                                                                                  |
| ---------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| National code, date of birth, card photo | Direct identifiers; fraud material      | Postgres (code, encrypted, 72 h), Core `files` (photo, 24 h); birth date never stored | Per-tenant field encryption, keyed HMAC after the check, timed deletion, never in events, reports, logs  |
| Reports and results                      | A wrong or leaked result harms a person | Postgres                                                                              | RLS, report access through Core's `authz/check`, every opening audited, watermark on screen, versioned   |
| Referee answers                          | Candid statements about a person        | Postgres (encrypted)                                                                  | Visible only to the asking organisation; redacted for sensitive mentions; candidate sees only completion |
| Issuer signing key                       | Lets anyone mint credentials            | Environment (Vault in a cluster)                                                      | Outside the database; rotation; key-compromise runbook                                                   |
| Consent records                          | Proof that a check was allowed          | Postgres, Core grants                                                                 | Signed snapshot of the exact text; kept 5 years                                                          |
| Link and invite tokens                   | Give access without an account          | Only a hash is stored                                                                 | 256-bit random, 7 days, one use or revocable, one-time code on top                                       |

## Trust boundaries and threats

### 1. Browser and phone to `tik-web` and `tik-portal`

| Threat                                                        | Control                                                                                                                                                            | Test                                            |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------- |
| Phishing: a copy of the consent page collects a national code | Every portal page shows the official domain and the organisation asking; Tik never asks for money or card details; link previewers get `no-referrer` and `noindex` | portal e2e (the domain is visible)              |
| Token theft through script                                    | The access token is in an httpOnly cookie, never reachable by JavaScript; the portal works with script off; CSP and `X-Frame-Options: DENY`                        | `auth.test.ts`; headers in `next.config.ts`     |
| CSRF on actions                                               | `SameSite=Lax` cookies, Next server actions' origin check, the upload route checks `Origin` against the host                                                       | upload route test                               |
| Open redirect after sign-in                                   | `returnTo` accepts only same-origin relative paths                                                                                                                 | `auth.test.ts`                                  |
| Brute force of a one-time code                                | 5 attempts per code, 3 sends per hour per token, rate limit per token and per IP                                                                                   | `test_requests_and_consent.py`, ratelimit tests |
| A referee opens the candidate's link or the reverse           | Tokens are bound to one request or one referee; the contact must not be the candidate's (hash compare, device compare)                                             | `test_employer_flow.py`                         |

### 2. `tik-web` and `tik-portal` to `tik-api`

| Threat                                            | Control                                                                                                                                                                                                                                     | Test                                              |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| Acting without consent                            | The API refuses an input for a check without an active consent (403 `consent_required`); `check_jobs` needs the consent by foreign key and a trigger; revoking cancels queued jobs in the same transaction                                  | `test_requests_and_consent.py`, migration trigger |
| Cross-tenant read                                 | RLS forced for a non-superuser role; the organisation comes from the token and the role from Core, never from a body field                                                                                                                  | integration suite runs as the restricted role     |
| An agent acting for a person beyond their consent | MCP tools carry classes; `request_verification` answers `pending_approval`; `share_credential` always does and needs the person's code; an exchanged token never passes a human-only check                                                  | `test_security.py`, MCP tool tests                |
| Enumerating national codes                        | Check digit before any provider call; 3 attempts per 24 hours and 5 per month per account; the answer is only match or no match for the person's own data; a code verified by another account goes to review and never reveals that account | `test_identity_flow.py`                           |
| Replay of a request                               | `Idempotency-Key` stores the first answer and refuses the same key for another request                                                                                                                                                      | idempotency tests                                 |

### 3. `tik-checks` to `tik-api` and to providers

| Threat                                                 | Control                                                                                                                                               | Test                                               |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------- |
| A worker or a stolen internal token reads inputs       | `/internal/v1` needs the shared token (mTLS in a cluster); inputs are decrypted only for the length of a run                                          | internal route tests                               |
| A provider is charged twice, or its answer is invented | Idempotency key per check and attempt; no guessed results: when providers are down the check says `awaiting_provider`; raw answers are never stored   | worker tests                                       |
| Sandbox data mistaken for real                         | Sandbox adapters label every result; refused in production; the label survives to the public page                                                     | unit and integration tests                         |
| A fake HR contact supplied by the candidate            | The HR form goes only to a contact on a verified company domain or found by Tik staff; a contact supplied only by the candidate becomes a manual task | `test_hr_form_only_goes_to_an_independent_contact` |

### 4. Credentials and shares

| Threat                                                 | Control                                                                                                                               | Test                        |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- |
| Disclosing the national code, birth date or photo      | Not claims of any credential; a request to disclose them is refused with `field-not-disclosable`; the share card shows field by field | `test_wallet_and_shares.py` |
| Forged or altered credential                           | ES256 SD-JWT; the verify endpoint reports signature, expiry, status and audience separately                                           | `test_vc.py`                |
| A revoked credential still accepted                    | Status list published within five minutes of a change; a deleted credential makes dependent shares 410                                | lifecycle tests             |
| Inferring who was verified from a status-list position | Random index in a 131,072-bit list; two lists                                                                                         | status list tests           |
| Share link guessed                                     | Random id plus an expiry; views are counted by kind without an IP                                                                     | share tests                 |
| Key compromise                                         | `kid` rotation; the old key only verifies; batch revocation by `kid` and re-issue ([runbook](runbooks/issuer-key-compromise.md))      | rotation tests              |

### 5. Tik and Core

| Threat                                | Control                                                                                                                              |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| A token meant for another product     | `iss`, `aud` (this product or `resana`), `exp` and scope verified against Core's JWKS; exchanged tokens carry the person and the run |
| An over-privileged service client     | The manifest lists exactly the Core scopes Tik's calls need; a unit test compares them with Core's route table                       |
| Audit tampering                       | Audit records go to Core's hash chain through the relay; none is deleted locally before Core has accepted it                         |
| Erased account reborn by a late event | Tombstone checked before any new subject; replay-safe consumers (`processed_events`)                                                 |

## Abuse cases

- **A hiring manager uses reports to discriminate.** No sensitive attribute is collected or shown; redaction removes sensitive mentions from referee words; there is no score; the candidate gets a copy, can explain before a negative decision (at least five working days) and can dispute.
- **A candidate coaches referees or invents referees.** Fraud signals (shared device or network, near-identical answers, answers under 60 seconds, disposable e-mail) only flag for a person; a referee cannot be the candidate; an employer may require a manager.
- **Staff browse the queue.** Staff see only the fields a task needs; two people decide negative results; every action is audited.
- **Unlicensed data sources.** Forbidden by policy: leaked databases, scraping, unlicensed "inquiry" services. Providers are licensed adapters behind an interface, at least two per kind.

## Not covered, and accepted for now

- Penetration testing and a formal review of the licensed providers' contracts happen before launch.
- The custodial wallet means Tik can in theory present a person's credential; the controls are the person's code, the audit trail and the absence of a Tik-initiated share.
- Browser-side Web Crypto offline storage of typed answers (spec) is not built; progress is saved on the server.
- Denial of service is handled at the edge and by the per-IP and per-token limits, not modelled here.
