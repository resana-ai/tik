# Provider outage

**Alert:** provider health shows `down` or `degraded` (`/console/providers`), or checks sit in `awaiting_provider` longer than an hour.

- **What the product does by itself.** Each kind has at least two providers. A call fails over to the next healthy one; a circuit breaker stops calling a failing provider. If none is healthy the check shows `awaiting_provider` with a retry time and carries on by itself; after 72 hours the candidate is offered the fallback path. A result is never guessed.
- **Look at:** the provider's status in the console, `provider_txns` error codes, the worker log (`provider_error`), the provider's own status page.
- **Do:** if one provider is the cause, lower its priority or switch it off in the console (one click, audited). If a provider fails on a specific input, leave it. If all are down, tell the affected candidates nothing: the page already says honestly that Tik is waiting.
- **Cost:** `provider_txns` reconciles daily with the provider's bill; an alert on a cost jump means a retry storm, which the idempotency key should prevent.
- **Over when:** no check is `awaiting_provider` and the provider is `healthy` for 15 minutes.
