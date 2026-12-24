# Upload Planner

Build reusable YouTube publishing schedules for multi-clip review. Keep immediate and manual scheduling unchanged.

1. Persist personal presets and native upload intent. Validate wall times, zones, gaps and optional daily caps. Balance clips in selection order with extras assigned to earlier intervals. Require a clip per interval. Reject impossible caps, overlap, past times and midnight overflow. Keep local times stable across daylight saving changes.
2. Add preset management under Settings. Preview dates, titles, thumbnails and exact times in multi-upload. Allow batch-only edits, reset, drag ordering and accessible moves. Apply each clip's time to all selected YouTube accounts.
3. Enforce access and exact timestamps, queue uploads now, send private videos with publishAt, distinguish provider acceptance from publication and preserve timing through retry. Never silently publish late or shift a planned time.
4. Verify distribution, UI and provider requests with synthetic data. Check migrations, lint, types and changelog. No external writes. Live verification requires an authorized channel.

Optional daily limit defaults to off. Balance across the minimum number of days to avoid a short last day. Require confirmation in YouTube Studio for subsequent external changes.

## Completed 2026-12-18

All four phases implemented. Browser coverage exercises preset creation, four-clip selection, drag reordering and exact per-clip submission. PostgreSQL coverage verifies immediate queueing, native confirmation, upcoming posts and duplicate job protection. Unit tests cover unconfirmed uploads, expired times, time zones and invalid presets.

Apply the additive database migrations before enabling new clients and workers. Presets are personal. The first date defaults to tomorrow in the preset zone. Only public YouTube destinations support this mode. Scheduled status records the original handoff. Check YouTube Studio for subsequent changes or actual publication. No live platform writes or deployment.
