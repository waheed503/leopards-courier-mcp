# Security policy

This is an unofficial, single-merchant integration. Never expose a server with merchant credentials directly to the public internet. Use stdio, a private tunnel with access controls, or an authenticated MCP gateway with per-user authorization. The HTTP listener binds to loopback and does not implement OAuth or multi-tenant isolation.

Keep credentials in a secret manager or process environment; never commit `.env`, courier PDFs, shipment data, API responses or webhook databases. Some GET endpoints require credentials in query parameters: disable HTTP debug/request URL logs and avoid proxies that log query strings. Carrier responses may include names, addresses, bank details and signed links; treat them as confidential and untrusted. Do not forward links automatically. No automatic mutation retries; after timeouts verify order IDs or CNs in the carrier portal. Confirmation flags are safety gates, not authentication or idempotency keys.

Webhook deployments need TLS, a private persistent database, authenticated access, a request rate limit and retention/deletion policies. Shared-secret header authentication is configurable and must be agreed with Leopards; the vendor does not document an HMAC signing scheme. Do not interpret arbitrary status codes as terminal. Unknown events are stored as received.

Report vulnerabilities privately to the repository maintainer (GitHub private vulnerability reporting if enabled), without posting merchant credentials or personal data in issues. Rotate compromised credentials immediately.

## Booking safety and release status

Use a persistent journal accessible only to the service account. The journal stores hashes of environment, API key and normalized order IDs, not raw order details. It must survive restarts and be shared across workers. An existing file's permissions are the operator's responsibility. Never delete reservations merely because a response failed; reconcile with the carrier first. The journal is not a distributed or carrier-side idempotency mechanism. Production writes additionally require `LCS_ALLOW_PRODUCTION_WRITES=true`.

No public release is approved until mandatory SDK tests, dependency audit, package build, and live staging acceptance tests pass. MCP confirmation is not proof of human approval. Configure client-side permissions and review raw carrier data carefully; it can include personal data, sensitive links and untrusted text.
