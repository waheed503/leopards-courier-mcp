# Pre-release audit — v0.2.0

**Release decision: BLOCKED.** Do not deploy to production or represent this version as fully verified. The audit compares the original implementation to the provided merchant API v2.0 (94 physical pages) and Push API v1.0 (5 pages). Original PDFs are not included.

## Evidence from this environment

- Python 3.13.5; 392 offline tests passed, 0 failed, 0 skipped, no warnings in the offline run.
- All 21 tool handlers exercised with independent expected request fixtures in staging and production, using HTTPX MockTransport. No live courier requests or orders were made.
- Coverage.py measured 93% combined statement/branch coverage across the package, including the entirely unexecuted SDK server module. This is not 93% protocol or live API coverage.
- `python -m compileall -q src tests` passed.
- Full `python -m pytest -q` fails collection because the official `mcp` dependency cannot be installed in this environment (no matching distribution available through the configured package index). The prior `pytest.importorskip` was removed. The three real SDK checks (registration, stdio, Streamable HTTP) are written but unexecuted, not counted as passing.
- Package build, dependency vulnerability scan, other Python versions and live account validation were not run. CI has required commands for these. No GitHub publication was performed.

## Changes and residual risk

| Area | Fix | Residual risk |
|---|---|---|
| API mapping | Independent fixtures cover every tool; both environments | Mocks are not carrier evidence; inconsistent URLs and response examples need verification |
| Booking | Atomic SQLite reservation before HTTP call; persists across success, error, timeout and process restart | No carrier idempotency; portal/other integration bookings and different keys or journals are not detected |
| Writes | Explicit opt-in, strict confirmation, second production gate, no retries or redirects | Human confirmation must be enforced by client/gateway; other mutation types lack durable replay prevention |
| Responses | Validate envelope, documented container types and critical write outputs | Nested record schemas not exhaustively validated; partial vendor failures may still be ambiguous |
| Webhook | Authenticate before parsing, enforce size/time format, reject duplicate headers, transactional deduplication, close DB handles | Shared secret is not a signed callback protocol; retention and secure storage remain deployment responsibilities |
| Privacy | Strip known credential fields and values; suppress HTTP request logs | Raw responses may contain PII and unexpected sensitive fields; upstream GET credential logging and SDK/client logging need deployment review |
| Packaging | CI coverage gate, no skips, build, dependency audit | CI has not actually run; dependency versions are ranges rather than a verified lockfile |

## Mandatory release gates (all unchecked unless evidence exists)

- [x] Offline mocked test run and compilation.
- [ ] Install official SDK and run **full** suite; no skip/xfail, no collection error. Fix any SDK compatibility or transport test errors.
- [ ] Run full CI on Python 3.10, 3.11, 3.12, 3.13; build wheel/sdist and install wheel in fresh venv; review dependency audit and generate a tested deployment lockfile.
- [ ] Obtain staging merchant credentials privately. Confirm both base URLs, authentication, permissions, documented request fields and output shapes for every read tool. Test pagination, dates, empty/no-match and invalid inputs against portal. Do not pass secrets on command line.
- [ ] Confirm batch endpoint spelling, load-sheet JSON URL, tariff units, shipper lookup parameters and advice codes with Leopards. Document the carrier's response, not guesses.
- [ ] With explicit staging approval, test booking one zero-COD and one COD synthetic shipment; verify correct recipient, weight, charge, order ID, CN and slip. Compare the ledger and carrier portal. Test duplicate attempts and uncertain-response reconciliation without replay.
- [ ] With explicit staging approval, test batch booking, cancellation, load sheet generation, shipper creation and advice updates. Check actual partial-failure behavior and returned identifiers.
- [ ] Verify invoice/payment/shipping charge records against known staging or separately authorized read-only production records; never assume invoice status proves bank deposit.
- [ ] Verify actual webhook headers, callback retries, timestamps, status values and duplicate events; confirm TLS, private storage, rate limits and retention. Test out-of-order events and concurrent callbacks.
- [ ] Confirm ChatGPT connection in the target plan, authorization and user confirmation behavior. Remote listener must not be exposed without an authenticated gateway. Confirm no credentials or personal data in gateway/SDK logs.
- [ ] Review unsupported binary PDF load-sheet mode (currently JSON only), remaining response schema gaps and operational recovery procedures. Implement or explicitly document before stable release.
- [ ] Verify archive contains only synthetic fixtures, original source, documentation and license; no credentials or merchant documents. Independent code review and maintainer sign-off before public push.

No test suite can prove that there are zero possible mistakes. The release gate must remain red until the missing real-world checks have evidence.
