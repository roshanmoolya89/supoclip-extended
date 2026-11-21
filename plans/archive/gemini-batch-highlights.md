# Gemini Batch for long YouTube highlights

- **Status** Completed and enabled locally
- **Started** 2026-11-21

## Phase 1 — Add an analysis case

- [x] Use the existing transcript window prompts, structured output, and ranking. Opt in to Gemini Batch for long YouTube highlights and submit only windows missing from the current checkpoints.

## Phase 2 — Reuse task retry and dispatch

- [x] Save the Google job before releasing the worker slot. Use existing batch dispatch to poll after restart. Save individual results before continuing or reporting an error.
- [x] Keep the existing retry action and cancellation. Use the saved submission label to recover a job after an uncertain response.

## Phase 3 — Verify and enable locally

- [x] Verify the request format, partial success, retry and restart recovery, cancellation, and the pending UI with mocked provider responses. Activate the option locally with the original failed task ready for user retry.

117 focused unit tests, 19 PostgreSQL integration tests, five frontend tests, the mobile planning-status Playwright smoke, and `make check` passed. A read-only check of the failed generation confirmed the existing model settings match its checkpoint and all 25 unfinished requests fit in one inline batch. The live Google submission is reserved for the user's retry. The flag is enabled on the healthy local API and worker, and the changelog entry is visible locally.
