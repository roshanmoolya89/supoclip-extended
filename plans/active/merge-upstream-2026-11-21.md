# Handoff: merge upstream `origin/main` into local `main` (2026-11-21)

**Status:** In review. All 40 conflict resolutions are staged. The merge is open and the commit requires explicit approval.
**Rollback:** `git merge --abort`. A backup branch, `backup/pre-merge-2026-11-21`, points at local `main` from before the merge (`4b3badd`).

## Goal and rules from the user

- Merge upstream (86 commits, up to `fef8af6`) into local `main` (16 local commits).
- When the two sides conflict, **keep the local behaviour** and still take upstream's other changes.
- If the merge can't be made to work, abort it.

## Done

### 1. `.env` (gitignored, not part of the merge)

- `NEXT_PUBLIC_APP_URL=http://localhost:3107`. The duplicate entry and the Cloudflare tunnel URLs are removed.
- `FRONTEND_PORT=3107` publishes the frontend on the callback port. The local frontend and API were rebuilt and verified healthy.
- `SOCIAL_OAUTH_REDIRECT_BASE_URL` and `SOCIAL_PUBLIC_MEDIA_BASE_URL` are commented out, so both fall back to the app URL.
- `SOCIAL_PUBLISHING_PROVIDERS=youtube`. The `INSTAGRAM_*` block is commented out.
  Instagram needs a public HTTPS URL because Meta downloads the video. YouTube works on localhost.
- Google returned `redirect_uri_mismatch` for `http://localhost:3107/api/social/callback/youtube`. Add that exact URI to the YouTube OAuth client's authorized redirect URIs, then start a fresh connection from the local app.

### 2. Conflict resolution (all 40 files)

The main overlaps, and how each was resolved:

- **Long-video parts.** Local has batches and split parts (`source_processing`, `task_batches`, `part_*` columns). Upstream #521 added a single picked range (`source.start_seconds`/`end_seconds`, `source_range.py`).
  - Both paths are kept, and the local one is primary.
  - In `api/routes/tasks.py`, a request that sends both `source_processing` and `start_seconds`/`end_seconds` gets a 422.
  - A `start_seconds`/`end_seconds` range is checked against `part_limit`. The whole video is then bounded only by `MAX_SOURCE_VIDEO_DURATION_SECONDS`, not by the plan limit, so upstream's range-picker UI works.
  - Team workspaces can use the section picker for one highlights task. Full-source splitting is personal-only because batches do not carry `team_id`.
- **Teams (upstream #500) and campaigns (local).**
  - Social repository, service and routes accept both `campaign_id` and `team_id`.
  - `campaign_id` is only passed to the repository when it is set.
  - `get_performance_by_campaign` is skipped for teams.
  - The schedule conflict check and batch publishing retain the verified workspace context through account and task lookups.
- **Dynamic edits / fx (upstream #479) and the MISFITZ campaign overlay (local).**
  - Both are wired through `video_utils`, `video_service`, `reframing` and `task_service`.
  - The campaign overlay wins over the fx chain (`reframing.composited`).
  - `campaign_creator` and `campaign_overlay` are passed only when they are not the default. This keeps upstream's exact-call "legacy pin" tests valid.
  - `misfitz_campaign` was added to `LEGACY_CAPTION_TEMPLATES` (`edit_fx/contracts.py`).
- **Self-host has no length limit (upstream #525).** Upstream's "no plan cap" is honoured. The local per-part limit (`MAX_SOURCE_PART_DURATION_SECONDS`) still applies, so longer videos are processed in parts.
- **Pro limit.** Defaults to 7200 s (upstream #520). The local part settings are kept in `config.py`, `.env.example`, `docker-compose.yml` and `docs/configuration.md`.
- **Composer (`home-app.tsx`).**
  - Uses the local captions panel, plus upstream's animated `CaptionStyleTiles` when `fxEnabled`.
  - Adds `data-tour="caption-styles"` and the fx canvas preview.
  - Keeps upstream's edits section, team allowance, too-long upsell and range offer.
  - The local `SOURCE_RANGE_REQUIRED` handling runs before upstream's `tooLong` offer.
- **Task page.** Keeps both settings blocks. It tracks a queued re-render as soon as the worker accepts it and patches the campaign attachment only when it changes.
- **`CHANGELOG.md`.** Merged by date; duplicate date headings are combined.
- **License.** The merge includes upstream's replacement of the AGPL-3.0 license file with its Noncommercial Source License v1.1.

### 3. Bugs found and fixed during verification

- `video_service`: `campaign_creator` was not passed into upstream's new `_create_single_clip`, so every clip render failed.
- `routes/social.py`: scheduling routes use the upstream auth helper, which supplies the verified team context.
- `youtube_proxy`: the local and upstream `download_audio_section` are unified. Direct mode works without a proxy, and `download_options(direct=True)` now sets `_youtube_overall_deadline`.
- `captions.py`: the MISFITZ end card now follows `time_map` (fx retiming).
- `edit_fx/beats_llm.py`: `ModelOutputError` (from the local `ai_output`) is classified as `invalid_output`.
- `_source_processing_limits`: a `None` plan limit on self-host no longer crashes.
- `init.sql` and `scripts/selfhost-schema-repair.sql`: the campaign tables and columns were added to the catch-up block. Upstream #481 builds fresh installs from `init.sql`.
- id/zh `home.sourceParts.splitEstimate` now use the ICU plural form, as the placeholder test expects.

### 4. Tests and fixtures updated, intentionally

- The legacy pin fixtures were re-captured with `LEGACY_PINS_WRITE=1`. The diff only adds the Montserrat font, the MISFITZ template and `campaign_id`.
- Count and version assertions were updated: cron jobs 10, legacy templates 8, Graph API `v26.0`.
- Two tests were adjusted to the merged policy: `test_self_host_accepts_long...` and `test_twitch_part_uses_the_range_length`.
- The task-page tests pick the first "More actions" button. The local download menu has the same label.

## Verification

- **Backend:** The full Linux run passed 5,898 tests. Three further tests passed with localhost Redis and a numeric address for the disposable database. Two tests were skipped. The remaining interview-frame test produced 51 of 60 frames with the image's FFmpeg, and the untouched upstream revision produced the same result in the same image. The test passed with the host media tools.
- **Frontend:** `make check` passed. The full coverage run passed all 2,264 tests with reduced worker count and a longer timeout. Focused runs verified the caption tiles, range dialog, task page, and changelog.
- **Backend integration:** Eight focused tests passed against disposable PostgreSQL and Redis, covering the team section picker, source batches, and social scheduling. Fresh `init.sql`, backend migrations, and schema repair created the campaign, clip social content, batch, and team tables.
- **Browser verification:** All 42 database-backed Playwright cases and all 134 browser workflow cases passed across the full runs and focused retries. The YouTube configuration case requires `PYTHON_DOTENV_DISABLED=1` when the local Compose environment has provider credentials.
- **MCP and rendering runtime:** MCP passed 151 tests with one skip. Deno passed 28 tests. Rebuilding the FX bundle produced the committed bundle.
- **Compose smoke:** Native ARM64 CPU images built and started with a disposable database and queue. The app signed in a demo user, rendered the changelog, created a campaign, admitted a short upload and a selected range, and showed a two-part batch. A synthetic clip rendered with the campaign overlay and exported with platform copy in a valid ZIP. Authentication with the live YouTube OAuth provider still needs the localhost callback registration.
- **Local Docker recovery (2026-11-22):** The development image included generated Next.js and Playwright output, and first-load compilation stalled at over 300% container CPU. Excluding those files reduced the build context to 57 MB. The rebuilt frontend served the home page and Social accounts settings on port 3107. The local frontend has a 1.5 CPU limit, the workers run native ARM64 images, and the health checks read the Redis heartbeat directly. The video, AI, and cron heartbeats passed, and the probe returned failure for a missing heartbeat.
- **Cleanup:** Removed both comparison worktrees after verifying their only untracked files were links to the test environment. Pruned the stale worktree entry and removed the disposable services.

## Next steps

1. Commit the merge after the user's explicit approval. Confirm `.env` remains ignored.
2. Rebuild and start the existing local Compose project. Verify its worker health and sign in to YouTube after the Google OAuth client accepts the localhost callback.

## Known trade-offs to raise with the user

- Splitting a video into parts isn't supported in team workspaces yet (422).
- Self-hosted installs still need parts above `MAX_SOURCE_PART_DURATION_SECONDS`. The user's `.env` sets `MAX_VIDEO_DURATION=10800`, so that limit is 3 h.
- Upstream's restricted CORS `allow_headers` list was not taken; the local `["*"]` is kept.
