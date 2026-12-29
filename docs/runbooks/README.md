# Runbooks

One page per alert. Each says what the alert means, what to look at first, what to do, and how to know it is over.

| Runbook                                                    | When                                                                     |
| ---------------------------------------------------------- | ------------------------------------------------------------------------ |
| [Issuer key compromise](issuer-key-compromise.md)          | A signing key leaked or is suspected                                     |
| [Provider outage](provider-outage.md)                      | Identity providers are down or degraded; checks show `awaiting_provider` |
| [PII in logs](pii-in-logs.md)                              | The daily leak scan found a national code, a mobile or a card number     |
| [Data subject request](dsr.md)                             | A delete or access request from Core is stuck or failed                  |
| [Stuck outbox or consumer](outbox-and-consumers.md)        | Events are not reaching Kafka, or Core's events are not being handled    |
| [Checks not progressing](checks-stuck.md)                  | Requests wait too long; the queue grows                                  |
| [Core unavailable](core-unavailable.md)                    | Codes, messages, files or authorisation fail                             |
| [Backup, restore and rollback](backup-restore-rollback.md) | Before a release, after losing data, or when a release must be undone    |
