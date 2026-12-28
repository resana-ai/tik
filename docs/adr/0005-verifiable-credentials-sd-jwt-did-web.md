# 5. Credentials are SD-JWT VC, issuer did:web, revocation by Bitstring Status List

- Status: accepted
- Date: 2026-12-07

## Context

The wallet must be verifiable by someone who does not trust Tik's screen, selective disclosure must exclude the national code, birth date and photo, and revocation must be fast (spec section 4).

## Decision

Credentials are SD-JWT VC signed with ES256 by `did:web:<host>`; the issuer document is `/.well-known/did.json`. Each credential takes a random index in a 131,072-bit status list (one list for revocation and one for suspension), published within five minutes of a change. A share is a presentation of chosen fields with an audience and an expiry, created with a fresh code bound to exactly those fields. The wallet is custodial in the MVP. The issuer key is read from the environment (Vault through an ExternalSecret in a cluster); the dev key is generated into an untracked env file.

## Consequences

Any SD-JWT VC library verifies a share. OpenID4VCI and OpenID4VP for external wallets are left for after the MVP (spec). Key compromise has a runbook: batch revocation of the key's credentials and re-issue.
