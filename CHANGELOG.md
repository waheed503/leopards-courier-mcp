# Changelog

## 0.2.0 — Pre-release, release gate blocked

- Isolated typed tool handlers from the SDK transport, tested exact documented wire payloads in both environments.
- Reject malformed success envelopes, contradictory errors, missing critical mutation identifiers and incomplete/mismatched batch results.
- Added atomic persistent order reservation guard and separate production write gate.
- Hardened credential redaction, VPC validation, duplicate advice handling and webhook timestamp/authentication handling.
- Expanded offline test matrix; real SDK registration and protocol checks mandatory, not skipped.
- Added coverage, build and dependency audit CI gates; live staging and SDK validation remain release blockers.

## 0.1.0 — Alpha

- Initial typed MCP tool set based on merchant API v2.0.
- Optional Push API v1.0 receiver with deduplication and minimal storage.
- Staging/read-only defaults, guarded mutations, mocked tests, documentation and CI.
- Live carrier validation and MCP transport smoke testing pending.
