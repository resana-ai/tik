# 10. A second person for negative results, identity fallback and disputes

- Status: accepted
- Date: 2026-12-07

## Context

A wrong negative result harms a person and exposes Tik legally (spec sections 10 and 13). Manual work is done by staff who may err or act alone.

## Decision

A decision of `not_verified` or `discrepancy`, an identity fallback and a dispute decision are first recorded as a proposal; only a second, different staff person repeating the same decision applies it. Staff see only the fields a task needs. Every proposal and decision is an audit record. `tik.ops:write` is a staff-only scope that Core grants to staff alone, and a configured list of user ids can narrow it further.

## Consequences

No single member of staff can harm someone alone. Throughput on negative results is lower, which is acceptable because they are rare.
