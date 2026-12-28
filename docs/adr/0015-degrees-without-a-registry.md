# 15. Degrees: document review and a signed inquiry, not a simulated registry

- Status: accepted
- Date: 2026-12-07

## Context

No official degree-verification API is available (spec section 8 and the open questions). Inventing one would be dishonest.

## Decision

A degree check is a document review plus an official inquiry to the university made by a person at Tik with the candidate's signed authorisation: a one-time code bound to the hash of the document and the university. Until it is answered the result is `document_reviewed`; unanswered after 20 working days it is `unable_to_verify` with an explanation. A closed or merged university goes to its legal successor when known. A degree from abroad is a document review only.

## Consequences

The degree flow works with people today and can take a registry API through the same adapter later. The result says how sure it is, and says nothing about the quality of a university.
