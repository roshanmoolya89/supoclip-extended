# Explain empty parts in source batches

- **Status** Completed
- **Created** 2026-11-21

Verify the reported task and its source batch against saved highlights, clip records, and worker logs. Explain empty parts on the task page and link to the batch's results. Check whether the worker can fetch the saved highlights without repeating analysis. Verify the task-to-batch flow with demo data.

## Findings

- The 7-hour, 36-minute recording has 16 saved transcript windows and 10 selected highlights. Parts 1, 2, and 6 had no selected highlights. Parts 3, 4, 5, 7, and 8 failed to fetch their selected video ranges.
- The worker's existing downloader still returns YouTube HTTP 429 and a sign-in challenge on a single saved range. Shared object storage and an alternate YouTube downloader are unavailable on this stack. The saved plan can be reused when the worker can access the source.
- The task page now identifies an empty part and opens the source batch. The standalone empty state continues to use its existing wording.

## Verification

- Both focused Playwright tests passed. The demo empty-part screenshot is in `frontend/test-results/source-batch-empty-part.png`.
- Frontend lint and type checks and four changelog tests passed. The entry renders on the local changelog. Both reported pages return HTTP 200.
- The wider Polish browser file passed 20 of 24 checks. Failures were in the task font menu, API key verification, and clip-length submission at two viewport sizes.
- The live batch remains blocked at YouTube video download. Its transcript and selected ranges are available for retry.
