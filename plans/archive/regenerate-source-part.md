# Regenerate a source part

- **Status** Completed
- **Created** 2026-11-22

Add a batch-page action that runs one finished part again using its saved source range and generation settings. A fresh generation keeps the original clips available and selects highlights independently of the original batch plan. Keep the existing retry flow for resuming failed work.

- [x] Reuse single-range batch creation, admission billing, and request idempotency.
- [x] Add the batch action and confirm what will be processed.
- [x] Verify ownership, range, saved settings, retries, and browser navigation.

The integration test verifies that the new run has its own task and exactly one part. It checks that the old task and its clips remain available and that retrying submission creates one charge. Worker tests verify fresh analysis with a reusable transcript. Lint, typecheck, 50 worker unit tests, six batch integration tests, 13 frontend tests, and the two focused Playwright cases passed. The local API route, batch page, changelog, and refreshed worker were checked on Compose.
