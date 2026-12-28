# 1. Record architecture decisions

- Status: accepted
- Date: 2026-12-07

## Context

Decisions that shape the code (stack, structure, contracts with Resana Core, privacy rules) must stay visible to whoever joins later, with the reason they were made.

## Decision

Every significant decision is an ADR in `docs/adr/NNNN-title.md` (context, decision, consequences), reviewed in the pull request that makes the change. A superseded ADR stays in place and links to its successor. Each deviation from the Persian spec (`docs/spec.fa.md`) has an ADR.

## Consequences

The reason behind the structure is versioned with the code. A reviewer can ask for an ADR when a change alters architecture without one.
