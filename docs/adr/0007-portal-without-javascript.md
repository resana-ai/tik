# 7. The portal is server-rendered; two-step forms keep state in a signed cookie

- Status: accepted
- Date: 2026-12-14

## Context

The portal serves a candidate, a referee and an HR contact on cheap Android phones and weak connections (spec: JS under 150 KB, LCP under 2.5 s on 3G). Many of them will not sign in, and some link previewers or privacy tools block script.

## Decision

`tik-portal` uses Next.js server components and server actions. The invitation, one-time code, check details and referee questionnaire use HTML forms. The browser keeps the current challenge or receipt in a signed, HttpOnly cookie for ten minutes. A receipt must match the invitation and the confirmed outcome before the page shows a success message. The language link and form enhancements load independently. The portal displays its official domain and marks invitation pages `noindex`.

### Native form navigation, 30 December 2026

The response header is `Referrer-Policy: no-referrer`. With scripting disabled, Chromium also strips the sending origin from a native form submission under this policy. Next.js then correctly rejects the POST because it cannot validate its origin.

Invitation routes and pages with a sign-out form therefore include a `noscript` referrer policy of `strict-origin`. Only a browser without scripting applies this exception. The browser can send the portal's public origin, including the port when present, on requests from that document. It does not include the invitation path, parameters or fragment. The policy suppresses referrers on an HTTPS-to-HTTP downgrade. Links to the external wallet and sign-in explicitly omit the referrer. The authentication redirect also keeps `no-referrer`. An anonymous visit to the home or privacy page has no exception.

The locale proxy sets a boolean rendering hint from the requested route and the presence of the sign-out cookies. The hint does not grant access. Server action origin checks still apply. The sign-out form additionally checks the configured application origin and clears only the portal cookies. It contacts Core for sign-out only for a signed-in session. The existing `POST /api/auth/logout` route shares the same destination and cookie handling.

## Consequences

The portal works with script off and on slow networks. The IndexedDB offline queue the spec describes for typed answers is not built: a referee's progress is saved to the server with the draft button, and the bundle is measured in docs/status.md.
