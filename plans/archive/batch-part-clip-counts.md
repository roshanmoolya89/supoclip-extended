# Batch part clip counts

- **Status** Completed
- **Created** 2026-11-22

Show how many clips each part of a split recording produced on the batch page. The batch response now includes a clip count for every part, and finished parts display it beside their source range so people can compare results before opening a part.

- [x] Counted generated clips per task in the batch repository query and returned `clips_count` for every part.
- [x] Displayed the count beside each part's source range, including `0 clips` for finished parts without results.
- [x] Added English, Spanish, Portuguese, German, Chinese, and Indonesian copy.
- [x] Added a frontend rendering test and a backend integration assertion.

Passed frontend lint, typecheck, the batch page test, the changelog test, and all six source batch integration tests against a dedicated PostgreSQL instance.
