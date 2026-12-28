# 12. AI only through Core, never in a result, always with a rule-based path

- Status: accepted
- Date: 2026-12-07

## Context

Spec section 7: a name match and a check result must not depend on a model; the referee summary must cite its sources; AI may be unavailable (no upstream key locally).

## Decision

Tik calls Core's AI API for four prompts (reference summary, discrepancy explanation, sensitive-mention detection, employer-name matching), versioned in `prompts/tik/` with eval sets, and never a model provider. Every use has a rule-based path that works and says so: redaction by rules and a label 'the summary is not ready yet', a fixed discrepancy sentence, an uncertain employer match going to a person. A summary point without valid citations is dropped. No model name appears in code, defaults, prompts or documents.

## Consequences

Results are deterministic. The model paths are tested with a stub of Core's AI API; live, with no key, the fallbacks are what runs.
