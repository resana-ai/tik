# 9. Keep as little as possible, and delete on a timer

- Status: accepted
- Date: 2026-12-07

## Context

A leak of identity data would end trust in the product (spec section 10). The national code space is small, so a plain hash is breakable.

## Decision

The national code is encrypted for the duration of the check and, at most 72 hours later, replaced by a keyed HMAC; the date of birth is used to match and never stored; the card photo goes to Core `files` and is deleted within 24 hours of the check ending; documents 30 days after the report; referee contact 30 days after completion and answers within the organisation's retention (at most 12 months); a provider's raw answer is never stored. Retention jobs run hourly or daily and write audit records. A daily scan searches logs and errors for national-code, mobile and card patterns.

## Consequences

The product can be deleted from without an investigation. The cost is that a result cannot be re-derived later: a dispute window of 30 days after delivery is the answer, and an open dispute keeps its evidence with the reason recorded.
