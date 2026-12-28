# Integration requests

What Tik needs from the other products and from Core, written so the coordinator can apply each one. Tik does not edit
any other repository. Each item says which repository, what must change, and how Tik's side was tested.

## 1. Kadr and Niroo: a verification step

Repository: `kadr-temp` (`apps/api`, a worker, `apps/web`) and `niroo-temp`. See the plan for the Resana-steps feature.

- Call Core's MCP gateway as the signed-in recruiter: tool `tik.list_verification_packages` (read) to offer packages;
  `tik.request_verification` (outward) to order. The gateway answers `pending_approval` with an `approval_id`; the
  recruiter's click is the approval (`POST /platform/v1/approvals/{id}/decision`), then repeat the identical call.
- Always pass `external_ref` = your own step id (for Kadr `kps_<ulid>`); it comes back unchanged on the tool answer and
  on every event about the request.
- Consume `tik.request.status_changed` (topic `tik.request`), `tik.check.completed` (`tik.check`),
  `tik.reference.completed` (`tik.reference`) and `tik.report.ready` (`tik.report`). Find the step by `external_ref`,
  check `tenant_id` equals your org, never regress a final status. Read the report with `tik.get_verification_report`
  (`request_id`); it never carries a national code, a birth date or a photo.
- Tik side tested: the MCP tool tests, the `external_ref` round trip on the request, the status events and the report
  event (`apps/api/tests/integration`), and `scripts/live_journey.py` on the shared stack.

## 2. Pazira and Fori

- Pazira: `tik.request_verification` with `purpose: onboarding` for a new hire, status from `tik.request.status_changed`;
  a valid wallet credential of the same type is offered to the person instead of a new check
  (`fulfilled_by_credential`, no charge to the employer).
- Fori: `tik.request_verification` with `purpose: pre_employment` for an hourly hire.

## 3. Resana Core v2

1. **Profile tick.** Consume `tik.credential.issued` and `tik.credential.revoked` (topic `tik.credential`, tenant
   `personal`) in the profile module: show the verified tick only when `visibility` is true and the credential is not
   revoked or past `expires_at`. Tik tests its side by emitting both events (contract examples in
   `contracts/events/`).
2. **Copilot suggestions and companion.** Add the Tik tools to the Copilot skill list and, where the companion keeps
   an allow-list of tools, to it: `tik.list_verification_packages`, `tik.get_verification_report`,
   `tik.list_my_credentials` (read), `tik.revoke_share` (write), `tik.request_verification`, `tik.share_credential`
   (outward). `share_credential` must always stay `pending_approval`, whatever the autonomy cap: the person confirms the
   fields with a one-time code in Tik.
3. **A candidate who is not in the organisation.** `GET /platform/v1/users/{id}` with a service token answers for a
   person "known to the calling product"; Tik reads the mobile and e-mail of a signed-in candidate through it. If Core
   answers 404 for a candidate with no org, Tik falls back to the claims of the person's own token (`email`), but the
   mobile of the account is then unknown and the candidate types it. Please confirm which behaviour is intended.
4. **Public pages behind a CDN.** The verify page and the status list may be cached for 60 seconds and five minutes
   (spec). Next.js cannot set a per-response `s-maxage` from a page; if Core's edge should cache them, give the route
   `Cache-Control` rules at the gateway for `/v/*` (link audience only) and `/api/v1/status-lists/*`.
5. **One-time codes to a person without an account.** Used today with `POST /otp` and `bind_hash` for referees and HR
   contacts; Tik relies on `destination_masked` in the answer and on the step-up token's `bind` claim equalling the hash.

## 4. Not requested, deliberately

- A registry or a university API: none exists; see ADR 0015 for the document review and the signed inquiry.
- A liveness provider: out of the MVP, and only ever through a licensed provider for identity matching.
