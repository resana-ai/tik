# 8. Persian first, and a name match is deterministic

- Status: accepted
- Date: 2026-12-07

## Context

Names and documents are Persian: ی/ي, ک/ك, half-spaces, vowel marks, 'سید/سیده', multi-part surnames, and an English form for foreign clients. A wrong match is a person wrongly rejected or wrongly verified.

## Decision

Both web apps are Persian first (RTL, Persian digits, Jalali dates, `fa` by default and no locale detection) with English. Name matching is code, never a model: normalisation, a fuzzy score on the normalised form, and a fixed transliteration table that offers only valid Latin spellings; the person chooses among them or enters the passport spelling, which then needs a document check. The accuracy test runs 500 pairs.

## Consequences

The match is explainable and reproducible, and testable at the 99 percent threshold the spec sets. Languages other than Persian and English are out of scope.
