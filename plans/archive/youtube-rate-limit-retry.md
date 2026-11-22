# YouTube rate limits during shared highlight batches

- **Status** Completed and archived on 2026-11-22.
- **Created** 2026-11-21

Share a cooldown across workers for direct YouTube fragment requests. Save automatic retry state with the part, reuse cached media and analysis, and give sign-in challenges a distinct failure. Verify that a deferred part releases the worker and can resume. Retry the failed parts of the reported batch through the existing API.

- Redis shares a cooldown with at least 60 seconds and honors a longer `Retry-After`. A sign-in challenge is recorded briefly for its video so other parts can report the same cause without repeating the request.
- PostgreSQL retains the part's next attempt, progress, and retry count. The batch dispatcher delays work until the attempt is due. Each part gets two automatic retries for its own HTTP 429 responses. Already downloaded media and the saved highlight plan are reusable.

## Verification

- Passed 289 focused backend tests, the sign-in classification test, 11 focused source-part and shared-batch tests on the final fallback code, the batch browser checks, frontend lint and type checks, and four changelog tests.
- Verified cooldown sharing and TTL extension with independent connections to local Redis. The batch screen shows the retry and the update renders in the local changelog.
- The existing batch accepted retries for parts 3, 4, 5, 7, and 8. All five reuse the saved Gemini plan.

- A read-only check of local PostgreSQL confirmed the eight-part batch with the saved highlight plan reached completion on all eight parts. It has ten saved clips and no parts queued, processing, or blocked by the provider.
