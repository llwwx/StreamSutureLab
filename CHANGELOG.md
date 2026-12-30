# Changelog

## Unreleased

- Read bounded raw UTF-8 SSE captures from --sse or audit_bytes(), including split code points and CRLF boundaries. Reject mixed inline and external input.


## 0.2.1

- Pin verified GitHub Actions revisions and standard runner labels.
- Build wheel and source distribution, then run installed CLI positive and negative controls from outside the checkout.
- Explicit UTF-8 and portable line endings; include fixtures and demo sources in the source distribution.

## 0.2.0

- OpenAI Responses function-call SSE reconstruction, delta/final reconciliation.
- New regression tests and refreshed real fixture reports.
- Editable SVG and 2160 × 1260 PNG demonstration, with local renderer source.

## 0.1.0

- Initial standalone CLI, library entry point, synthetic positive and negative controls, automated tests, 0BSD license.
