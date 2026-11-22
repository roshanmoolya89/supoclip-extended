# Published clip badges

- **Status** Completed
- **Created** 2026-11-22

Show a Published badge on generated clip cards after a social post for that clip finishes publishing. The task page refreshes the badges with its existing publishing poll. The API returns the published clip IDs for the whole task in the current workspace so older publications remain visible when the recent post list reaches its limit.

- [x] Added the badge to clip tiles, series parts, and recap and trailer cards.
- [x] Verified published and scheduled states, automatic updates, and older publications beyond the post list limit.

Passed lint, typecheck, 196 backend tests with a dedicated PostgreSQL instance, 67 frontend tests including the changelog, and two Playwright checks. Verified the changelog in the local app. The mobile demo screenshot is in `frontend/test-results/published-clip-cards.png`.

Follow-up verification on the merged branch restored the task lookup return value after publishing tests reported that existing tasks were missing. The publishing round trip now checks that the badge data contains the newly published clip ID. Passed 202 backend tests, 67 frontend tests, lint and typecheck, and the mobile Playwright check against the local Compose app. Recreated the local frontend container to refresh its changelog mount and verified both entries.
