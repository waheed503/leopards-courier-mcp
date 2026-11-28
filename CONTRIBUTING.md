# Contributing

Create a branch and install `python -m pip install -e '.[dev,webhook]'`. Run `python -m pytest -q` before submitting a PR. Keep changes focused, add mocked request/response tests for endpoints, preserve vendor field spelling, and document differences between staging and production. Do not use actual merchant/customer details in fixtures. Verify mutations in a staging account only, with explicit permission. Never add silent endpoint fallbacks or mutation retries. Include evidence of carrier behavior when resolving API ambiguities; do not attach private vendor PDFs.
