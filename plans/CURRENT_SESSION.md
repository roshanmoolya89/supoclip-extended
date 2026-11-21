# Current Session State & Handoff Index

## Completed — Batch part clip counts (2026-11-22)

- **Work Completed**: The batch page now shows how many clips each part produced beside its source range, including `0 clips` for finished parts without results. The batch response returns a per-part `clips_count`. Added copy in all six locales, a batch page rendering test, and a backend integration assertion. [Archived plan](archive/batch-part-clip-counts.md)
- **Priority Note**: The merge still requires approval to commit. Frontend and backend sources are mounted into the local Compose services, so the change is live without a rebuild.
- **Next Task to Handle**: After merge approval, continue phase 2 of [provider-aware AI validation and batching](active/provider-aware-ai-batches.md) by adding model capability checks and generalizing durable batch state.
- **Handoff Checklist**: Frontend lint and typecheck pass. The batch page test, changelog test, and all six source batch integration tests pass against a disposable PostgreSQL instance. Changes are unstaged on top of the pending merge.

## Completed — Published clip badges (2026-11-22)

- **Work Completed**: Added a Published badge on clip tiles, series parts, recaps, and trailers. The badge updates when publishing completes and uses the full task's published clip IDs. Lint, typecheck, 196 backend tests, 67 frontend tests, and two Playwright checks passed. [Archived plan](archive/published-clip-badges.md)
- **Priority Note**: The merge still requires approval to commit.
- **Next Task to Handle**: After merge approval, continue phase 2 of [provider-aware AI validation and batching](active/provider-aware-ai-batches.md) by adding model capability checks and generalizing durable batch state.
- **Handoff Checklist**: The local Compose app is healthy and serves the updated changelog. The browser test used demo data and mocked publishing. The feature changes are unstaged on top of the pending merge.

## Completed — Regenerate a source part (2026-11-22)

- **Work Completed**: Added a batch-page action to regenerate one finished range using its saved settings. The new run performs fresh analysis and keeps the original generation available. Lint, typecheck, worker and API tests, and browser checks passed. [Archived plan](archive/regenerate-source-part.md)
- **Priority Note**: Starting the action creates a new generation with normal processing allowance checks. The earlier merge still requires approval to commit.
- **Next Task to Handle**: After merge approval, resume [provider-aware AI validation and batching](active/provider-aware-ai-batches.md). Long-recording verification remains next in the backlog.
- **Handoff Checklist**: The feature is available in the local Compose app, the worker heartbeat is healthy, and the disposable test services were removed. The feature changes are unstaged on top of the pending merge.

## In review — Upstream merge (2026-11-21)

- **Work Completed**: Resolved and staged the merge. Verified animated captions, workspace-scoped scheduling, dynamic edits on split tasks, and the team section picker. Rebuilt the images, passed frontend, MCP, and browser suites, and reproduced the remaining Linux interview test failure on upstream. Removed the comparison worktrees. See the [merge plan](active/merge-upstream-2026-11-21.md) for test results.
- **Priority Note**: Get explicit approval before committing the merge. The existing local Compose project serves its previous images until the merged images are brought up. The Google OAuth client needs the localhost callback before the YouTube connection can complete.
- **Next Task to Handle**: Commit after approval, then rebuild the local Compose project and verify YouTube OAuth. Resume [provider-aware AI validation and batching](active/provider-aware-ai-batches.md) after the merge.
- **Handoff Checklist**: `MERGE_HEAD` and the pre-merge backup branch are available. The staged changes are ready for review and `.env` is ignored. The existing local Compose project is healthy and the disposable services have been removed.

## Completed — Source batch empty part (2026-11-21)

- **Work Completed**: Verified that the reported task had no assigned highlights and the batch had ten saved highlights across five other parts. The empty part now links to the full batch. Two focused Playwright tests, four changelog tests, and `make check` passed. The local changelog renders the entry. [Archived plan](archive/source-batch-empty-part.md)
- **Priority Note**: YouTube returned HTTP 429 and a sign-in challenge on a fresh download check. The local stack has neither an alternate downloader nor shared object storage configured. The five failed parts can reuse the saved transcript and highlights when video access is available.
- **Next Task to Handle**: Provider-aware AI validation and batching. Continue the current phase from its [active plan](active/provider-aware-ai-batches.md). The next queued task is [long-recording verification](active/long-video-range-and-splitting.md).
- **Handoff Checklist**: Local containers are healthy. The UI and plan changes remain uncommitted. The demo screenshot is in `frontend/test-results/source-batch-empty-part.png`. The wider Polish browser file passed 20 of 24 checks, with failures in the task font menu, API key verification, and clip-length submission.

## In progress — Provider-aware AI validation and batching (2026-11-21)

- **Work Completed**: Added shared completion and schema checks for interactive language-model output and individual batch replies. Connected the common agent runner, social captions, AI editor, cancellation reviews, and Gemini Batch. Gemini retries reuse saved windows and reject duplicate or ambiguously keyed results. Passed 174 focused unit tests, 13 PostgreSQL integration tests, and four changelog tests. [Active plan](active/provider-aware-ai-batches.md)
- **Priority Note**: Gemini remains the native Batch transport in the current code. OpenAI, Anthropic, and OpenRouter have distinct native APIs to integrate. Ollama uses individually queued inference calls.
- **Next Task to Handle**: Phase 2 of the provider-aware plan. Add a model-capability lookup per provider and generalize durable submit, poll, and cancel state while testing compatibility with existing Gemini jobs. Then integrate OpenAI as the first additional adapter.
- **Handoff Checklist**: Phase 1 changes are uncommitted. The local changelog renders the update. Verification used test clients and a dedicated PostgreSQL database.

## Completed — Model-specific Gemini Batch output limits (2026-11-21)

- **Work Completed**: Added one model metadata lookup per new Batch submission. The per-window output budget uses the smaller of the model limit and 8,192 tokens. Lower limits reduce the number of requested clips. The submitted budget is recorded with the job. Passed 31 focused backend tests and four changelog tests. The local changelog renders the update. [Archived plan](archive/gemini-batch-model-output-limits.md)
- **Priority Note**: The configured Gemini 3 Flash Preview advertised a 65,536-token model limit, so the local workflow uses 8,192 per window. The retry still has 27 of 46 analyzed windows saved. A paid batch with this guard is pending the user's retry.
- **Next Task to Handle**: Long-recording verification. Verify a full-length render and the shared-storage fallback with a suitable test source and storage configuration. [Long video plan](active/long-video-range-and-splitting.md)
- **Handoff Checklist**: Restarted the local worker after confirming no dispatched or active video jobs. The working-tree changes remain uncommitted.

## Completed — Gemini Batch output recovery (2026-11-21)

- **Work Completed**: Updated structured Gemini Batch requests with an explicit schema, five clips per window, and an 8,192-token output cap. Recovered six windows from the completed paid job using the saved transcript. Passed 43 focused backend tests and four changelog tests. The local changelog renders the fix. [Archived plan](archive/gemini-batch-output-recovery.md)
- **Priority Note**: The local task has all 16 transcript shards and 27 of 46 analysis windows saved. The user can retry the 19 missing windows from the task page. This will be the first live submission using the updated request.
- **Next Task to Handle**: Long-recording verification. Verify a full-length render and the shared-storage fallback with a suitable test source and storage configuration. [Long video plan](active/long-video-range-and-splitting.md)
- **Handoff Checklist**: The local API, worker, and frontend are healthy. The worker restarted with an empty video queue, and Gemini Batch is enabled. Sibling parts still await the shared analysis. Source changes are uncommitted.

## Completed — Gemini Batch for long YouTube highlights (2026-11-21)

- **Work Completed**: Added Gemini Batch analysis to the existing Retry Generation and batch dispatch path. Provider jobs survive a worker restart, and partial output is checkpointed. Passed 117 focused unit tests, 19 PostgreSQL integration tests, five frontend tests, the mobile waiting-state smoke, and `make check`. The updated changelog renders locally. [Archived phases](archive/gemini-batch-highlights.md)
- **Priority Note**: Gemini 3 Flash Preview Batch requires a billing-enabled Google project. One read-only check confirmed that the failed local recording retains 16 transcript shards and 21 completed analysis windows and that all 25 remaining requests fit in one batch.
- **Next Task to Handle**: Verify a full-length render and the shared-storage fallback using a suitable test source and storage configuration. The failed local YouTube job is available for the user's normal retry, which will start its first paid Batch submission if the Google project allows it. [Long video plan](active/long-video-range-and-splitting.md)
- **Handoff Checklist**: The local API, worker, and frontend are healthy. Gemini Batch is enabled in the local Compose environment. The video queue is empty, and sibling parts await the saved analysis. Source changes are uncommitted. The demo screenshot is in `frontend/test-results/gemini-batch-wait.png`.

## Completed — Shared transcript for long YouTube highlights (2026-11-21)

- **Work Completed**: Finished the four implementation phases. Full YouTube highlights batches reuse one source timeline, checkpoint transcription and LLM windows, and render each selected moment once at its original timestamps. A live 20-second section across the four-hour mark, 167 backend unit tests, 18 PostgreSQL integration tests, five frontend tests, the mobile planning-status Playwright smoke, and `make check` passed. The local changelog includes the entry. [Archived phases](archive/shared-youtube-transcript.md)
- **Priority Note**: The feature is enabled only on the local stack. The live check verified media using sample highlight timestamps. The full paid recording generation and live shared-storage fallback remain open under the long-video plan.
- **Next Task to Handle**: Verify a full-length render and the shared-storage fallback using a suitable test source and storage configuration. [Long video plan](active/long-video-range-and-splitting.md)
- **Handoff Checklist**: The API, worker and frontend are healthy. The video queue is empty. The database migration is applied locally. Source changes remain uncommitted. The test screenshot is in `frontend/test-results/shared-transcript-planning.png`.

## Completed — Audio-first YouTube source parts (2026-11-21)

- **Work Completed**: Routed YouTube highlight tasks for ranges and batch parts through audio-only analysis and bounded video downloads. Confirmed an exact 45-second audio section and 20-second selected video section from a live source. Focused Docker runs passed 131 and 29 tests with overlapping coverage, including paid-stage checkpoint and caption timing regressions and five PostgreSQL batch cases. Four changelog tests passed, and the entry rendered on local `/changelog`. [Archived plan](archive/youtube-part-audio-first.md)
- **Priority Note**: Source parts are still analyzed separately. Captions and selected clip timestamps are rebased through the stitched video and part clocks. The live smoke verified media with sample clip selections, and automated tests mocked the paid stages.
- **Next Task to Handle**: Shared transcript for long YouTube batches. Persist source-level transcript windows and durable word timings, then feed the existing extractor context across fixed part boundaries. Assign each selected clip to a single child based on its original-source timestamps. [Transcript plan](active/source-preflight-and-smart-splits.md#decision-on-2026-11-21)
- **Handoff Checklist**: The local worker was restarted with an empty video queue. Existing changes remain in the working tree.

## Decision — Reuse the existing highlight extractor (2026-11-21)

- **Work Completed**: Confirmed that the existing extractor analyzes overlapping windows, validates clip lengths, and deduplicates and ranks candidates. Recorded the decision to defer the separate natural-break planner. Application code did not change for this decision.
- **Priority Note**: Long-source batches still materialize fixed media ranges independently. Reusing the existing extractor across a batch would require feeding it a shared source transcript with original timestamps.
- **Next Task to Handle**: Long-recording verification. Verify a full-length render using the existing batch flow. [Long video plan](active/long-video-range-and-splitting.md)

## Completed — Direct YouTube source parts (2026-11-21)

- **Work Completed**: Enabled direct native YouTube section downloads for source parts and increased the bounded HLS playlist limit to 16 MB. Verified two exact 30-second ranges from the reported recording. Passed 168 backend unit tests, five PostgreSQL batch tests, five frontend unit tests, the mocked mobile composer smoke, and `make check`. Verified the entry on the local `/changelog`. [Archived plan](archive/direct-youtube-source-parts.md)
- **Priority Note**: A section download still depends on YouTube serving timed formats to the worker. The shared-storage fallback and full-length generation remain under review in the long-video plan.
- **Next Task to Handle**: Long-recording verification. Verify a full-length render using the existing batch flow.
- **Handoff Checklist**: The local API auto-reloaded and the worker restarted after the video queue drained. Both are healthy, and the video queue is empty. Working-tree edits remain uncommitted.

## Active task — Early source validation and smart split points (2026-11-19)

Active plan: [Early source validation and smart split points](active/source-preflight-and-smart-splits.md).

- **Work Completed**: Implemented inline link verification, verified duration and split estimates, temporary failure retry, and uploaded-file estimates. Verified the mobile composer and processing dialog against a live 39,140-second Twitch VOD. The Redis cache is scoped by user, exact source URL, and source limit and expires after two minutes. The changelog entry renders on local `/changelog`.
- **Priority Note**: Task creation retains authority over current billing and source limits. The local API and worker now use a 25-hour original recording ceiling with a three-hour per-part limit. Active VODs report their in-progress state and can be retried after the stream ends. Shared object storage is still required to verify the previous plan's remote full-download fallback.
- **Next Task to Handle**: Long-recording verification. See the decision above for the scope of transcript and highlight planning.
- **Handoff Checklist**: Local API, frontend, and worker are running, with zero queued or processing video tasks after the smoke check. `make check`, 67 focused backend tests, 53 frontend tests, and four targeted Playwright scenarios passed. The wider Playwright polish file passed 19 scenarios and failed four in caption controls, API key settings, and clip-length preferences. Working-tree changes remain uncommitted. Local browser evidence is in `temp/source-preflight-local/`.
- **Source limit follow-up**: The browser verified the in-progress message on a growing Twitch recording and opened processing choices on a finished VOD. All 134 backend regression tests, 20 frontend changelog and billing tests, and `make check` passed. Follow-up browser evidence is in `temp/long-twitch-vod/`.

## In review — Long video range selection and automatic splitting (2026-11-19)

Active plan: [Long video range selection and splitting](active/long-video-range-and-splitting.md). Implement the composer choice, durable batch and part metadata, original-source timestamps, and retry/cancel using the existing task pipeline.

- **Work Completed**: Implemented the long-source composer and batch page, durable queuing and retry/cancel, and absolute clip timestamps. After the container restart, the live worker rendered a 26.53-second clip from a 90-second range of a 39,140-second Twitch VOD. A separate live split created and cancelled all eight parts. The mobile Playwright flow and focused PostgreSQL/queue tests passed.
- **Priority Note**: The local stack inherits a three-hour part limit from `MAX_VIDEO_DURATION`. `MAX_SOURCE_PART_DURATION_SECONDS` overrides it. Whole-download fallback uses shared object storage.
- **Next Task to Handle**: Complete the active plan's manual stress run and verify the live object-storage fallback when that storage is available. Keep Instagram parked during account re-verification.
- **Handoff Checklist**: The local API, worker, and frontend are healthy. The live editor preview passed and zero video jobs remain queued or processing. Working-tree changes remain uncommitted. `make check`, focused backend and frontend suites, and the mobile browser smoke passed.

## Parked — Instagram OAuth (2026-11-19)

[Instagram OAuth setup and live publishing validation](active/instagram-oauth-setup.md) is parked. The user confirmed the test account was disabled.

### 1. Work Completed
- Supported `INSTAGRAM_CONFIG_ID` and `INSTAGRAM_OAUTH_URI` in `backend/src/config.py`.
- Implemented Meta Unified Login / Facebook Login for Business in `backend/src/social/instagram.py`:
  - `build_authorize_url` using Meta's Dialog OAuth with `config_id` and URL template support.
  - `exchange_code` with `https://graph.facebook.com/v21.0/oauth/access_token` and 60-day token exchange via `grant_type=fb_exchange_token`.
  - `fetch_profile` discovering Instagram professional accounts from `/me/assigned_instagram_accounts` and `/me/accounts`.
  - Container creation and publish routing to `/{ig_user_id}/media` and `/{ig_user_id}/media_publish`.
  - Sensitive token parameter redaction (`fb_exchange_token`) in `backend/src/social/base.py`.
- Automated test coverage: 136/136 tests passing in `test_social_providers.py` and `test_social_service.py`. `make check` passed.
- 2026-11-19: The user confirmed the Unified Login connection. Investigated a previous Reel failure (`2207077`), reproduced the public media `HEAD` timeout, and fixed it by forwarding `HEAD` end to end. A synthetic MP4 passed full, range, and metadata requests through the local API, frontend, and public tunnel. Fixed account discovery for entries lacking an ID and updated the env template, configuration docs, and changelog. The 139 backend tests, 14 frontend tests, and `make check` passed. The new entry rendered on local `/changelog`.
- 2026-11-19: The approved demo was queued and Meta rejected container creation with Graph error `100`, subcode `33`. The stored system-user token includes publishing permission but returns zero assigned Instagram accounts. A reconnect did not update the stored token, and the browser showed an Instagram disabled-account screen. No Reel permalink was generated.

### 2. Instagram Unified Login Architecture & Process
The end-to-end lifecycle for Instagram via Meta Unified Login / Facebook Login for Business is structured as follows:

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Frontend as SupoClip UI
    participant Backend as SupoClip API
    participant MetaOAuth as Meta Dialog OAuth
    participant MetaGraph as Meta Graph API v21.0

    Note over User,Backend: Phase 1: Handshake Initiation
    User->>Frontend: Click "Connect Instagram Reels" (/settings/social)
    Frontend->>Backend: GET /api/social/connect/instagram
    Backend->>Backend: Generate CSRF state & build authorize URL with config_id / template
    Backend-->>Frontend: Return Dialog OAuth URL
    Frontend->>MetaOAuth: Redirect user to facebook.com/dialog/oauth?config_id=...&state=...

    Note over User,MetaGraph: Phase 2: Authorization & Token Exchange
    User->>MetaOAuth: Approves permissions (Business / Creator Account)
    MetaOAuth->>Frontend: Redirect to /api/social/callback/instagram?code=...&state=...
    Frontend->>Backend: POST /social/connections/instagram/callback
    Backend->>MetaGraph: GET /oauth/access_token (code, client_id, client_secret)
    MetaGraph-->>Backend: Return short-lived user access token
    Backend->>MetaGraph: GET /oauth/access_token?grant_type=fb_exchange_token
    MetaGraph-->>Backend: Return 60-day long-lived access token

    Note over Backend,MetaGraph: Phase 3: Account Discovery & Persistence
    Backend->>MetaGraph: GET /me/assigned_instagram_accounts
    alt Found in assigned accounts
        MetaGraph-->>Backend: Return ig_user_id, username, profile pic
    else Fallback to connected pages
        Backend->>MetaGraph: GET /me/accounts?fields=instagram_business_account
        MetaGraph-->>Backend: Return page's instagram_business_account
    end
    Backend->>Backend: Store encrypted tokens + metadata (ig_user_id) in database
    Backend-->>Frontend: Success redirect -> UI displays connected account

    Note over Frontend,MetaGraph: Phase 4: Reels Publishing & Verification
    User->>Frontend: Publish Reel from Task Clip
    Frontend->>Backend: POST /api/social/posts
    Backend->>MetaGraph: POST /{ig_user_id}/media (video_url, REELS caption)
    MetaGraph-->>Backend: Return container_id (pending_handle)
    loop Background Worker Status Poll
        Backend->>MetaGraph: GET /{container_id}?fields=status_code,status
        MetaGraph-->>Backend: status_code=IN_PROGRESS -> wait / poll
    end
    Note over Backend,MetaGraph: Container status reaches FINISHED
    Backend->>Backend: Atomically claim publish lease in database
    Backend->>MetaGraph: POST /{ig_user_id}/media_publish?creation_id={container_id}
    MetaGraph-->>Backend: Return media_id (published)
    Backend->>MetaGraph: GET /{media_id}?fields=permalink
    MetaGraph-->>Backend: Return Instagram permalink
    Backend->>Backend: Mark post published with live permalink
```

### 3. Operational Process & Runbook

#### A. Required Environment Configuration ([`.env`](../.env))
```env
INSTAGRAM_APP_ID=<your-meta-app-id>
INSTAGRAM_APP_SECRET=<your-meta-app-secret>
INSTAGRAM_CONFIG_ID=<your-config-id>
INSTAGRAM_OAUTH_URI=https://www.facebook.com/dialog/oauth?client_id=...&config_id=...&...
SOCIAL_PUBLISHING_PROVIDERS=youtube,tiktok,instagram
SOCIAL_OAUTH_REDIRECT_BASE_URL=https://<your-tunnel-domain>
SOCIAL_PUBLIC_MEDIA_BASE_URL=https://<your-tunnel-domain>
```

#### B. Service Reload
After changing the Compose `.env` settings:
- Docker environment:
  ```bash
  docker compose up -d backend worker
  ```
- Local environment:
  Restart the `uvicorn src.main:app` process.

#### C. Live OAuth & Publishing Verification Procedure
1. Verify Cloudflare tunnel is running and reachable on `SOCIAL_OAUTH_REDIRECT_BASE_URL`.
2. Confirm Meta Developer Console has `https://<tunnel-domain>/api/social/callback/instagram` in **Valid OAuth Redirect URIs**.
3. Sign in to SupoClip on the public tunnel origin, then open `/settings/social` and click **Connect** on Instagram Reels.
4. Authorize via Meta dialog. Verify:
   - Account appears in `/settings/social` with the correct Instagram username and profile picture.
   - Database record created in `social_accounts` with encrypted tokens and `metadata.ig_user_id`.
5. Open any rendered task clip at `/tasks/[id]`, open the publisher drawer, select the connected Instagram account, and submit.
6. Verify worker container processes the upload:
   - `container_id` created via `POST /{ig_user_id}/media`.
   - Poller confirms `status_code: FINISHED`.
   - Reel published via `POST /{ig_user_id}/media_publish`.
   - Live Instagram permalink generated and displayed in SupoClip.

### 4. Priority Note & Handoff
- **Priority Note**: Do not close or archive this active task until real browser OAuth and a live demo Reel publication succeed.
- **Next Task to Handle**: Verify an active professional account is assigned in Meta. Retry the existing demo on the approved destination, verify the permalink, and record container processing time.
- **Handoff**: Working tree has existing uncommitted edits and local `main` has diverged from `origin/main`. The local API and worker are healthy and the tunnel media smoke test passed. The demo post is failed and awaits a usable Meta account assignment.

---

Historical completed session follows:

> **Last Updated**: 2026-11-18 (Asia/Kolkata)
>
> **Session State**: Ready for Next Task
>
> **Archived Plan**: [`plans/archive/campaign-opt-out-semantics.md`](archive/campaign-opt-out-semantics.md)

---

## 1. Active Task & Status
- **Current Task**: Campaign Opt-out Semantics (Explicit null vs Account Default)
- **Status**: Completed (Archived)
- **Reference Plan**: [`plans/archive/campaign-opt-out-semantics.md`](archive/campaign-opt-out-semantics.md)
- **Next Task in Queue**: *(None currently active in backlog. Ready for next task prioritization).*

## 2. Work Completed in Latest Session
1. **Backend Task Campaign Resolution (`_resolve_task_campaign`)**:
   - Updated `_resolve_task_campaign` in [`backend/src/api/routes/tasks.py`](../backend/src/api/routes/tasks.py) to accept `has_campaign_field: bool`.
   - When `campaign_id` is omitted (`has_campaign_field=False`), it falls back to the user's default campaign (`get_default_campaign`) if configured.
   - When `campaign_id: null` is explicitly passed (`has_campaign_field=True` and `requested is None`), it resolves to `None` (explicit opt-out), preventing default campaigns from overriding user intent.
   - Preserved strict validation for string campaign IDs (valid ID returns campaign ID; whitespace/non-string raises 422; unknown ID raises 404).
   - In `POST /tasks`, passed `has_campaign = "campaign_id" in data` so requests with `"campaign_id": null` create unassigned tasks without applying campaign rules.
2. **Social Content Generation & Archive Export Safety**:
   - In [`backend/src/services/social_content/generation.py`](../backend/src/services/social_content/generation.py), removed automatic assignment of `default_camp` and mutation of `task.campaign_id` via `update_task_fields` in `generate_for_clip` and `generate_for_task`. Unassigned tasks now cleanly fall back to `Standard Social` copy rules without modifying the task's database state.
   - In `export_campaign_clips_archive` in [`backend/src/api/routes/tasks.py`](../backend/src/api/routes/tasks.py), removed fallback to `get_default_campaign` so export overview packages accurately reflect unassigned tasks.
3. **Automated Testing & Verification**:
   - Added unit tests in [`backend/tests/unit/test_campaign_validation.py`](../backend/tests/unit/test_campaign_validation.py):
     - `test_resolve_task_campaign_omitted_returns_default`: verifies omitted field resolves to default campaign (or None if no default).
     - `test_resolve_task_campaign_explicit_null_opts_out`: verifies explicit `{"campaign_id": null}` returns `None` without querying default campaigns.
     - `test_resolve_task_campaign_valid_id`: verifies valid campaign ID resolution.
     - `test_resolve_task_campaign_validation_errors`: verifies 422 for empty/whitespace/non-string values and 404 for unknown IDs.
   - Added unit test in [`backend/tests/unit/test_social_content_generation.py`](../backend/tests/unit/test_social_content_generation.py):
     - `test_generate_for_clip_with_null_campaign_uses_standard_social_without_mutating_task`: verifies that clips on tasks with `campaign_id: None` generate using Standard Social and never query or overwrite the task's campaign with account defaults.
   - Full test passes:
     - `test_campaign_validation.py` (18/18 passed).
     - `test_social_content_generation.py` (23/23 passed).
     - `test_social_service.py` (86/86 passed).
     - `frontend/src/components/home-app.test.tsx` campaign workflow tests (5/5 passed).
     - `make check` (eslint + typecheck) passed with 0 warnings/errors.
     - `changelog.test.ts` passed (4/4 passed).
   - Root [`CHANGELOG.md`](../CHANGELOG.md) updated under `## 2026-11-18`.

## 3. In-Flight State & Open Files
- **Working tree**: Clean working edits across `backend/src/api/routes/tasks.py`, `backend/src/services/social_content/generation.py`, `backend/tests/unit/test_campaign_validation.py`, `backend/tests/unit/test_social_content_generation.py`, `CHANGELOG.md`, `plans/`.
- **Containers**: All docker containers healthy (`supoclip-backend`, `supoclip-worker`, `supoclip-postgres`, `supoclip-redis`, `supoclip-frontend`).

## 4. Priority Note
- Explicit `campaign_id: null` ensures that users who choose "No campaign" in the composer or detach a campaign via settings sheet will never have their tasks co-opted by an account default campaign.

## 5. Next Task to Handle
- **Task**: Backlog Grooming & Next Feature Priority
- **Backlog Reference**: [`plans/BACKLOG.md`](BACKLOG.md)
- **Status**: Ready for user requirements on the next focus area.

---

## Handoff Checklist
- [x] Campaign Opt-out Semantics completed and verified end-to-end.
- [x] Plan archived to `plans/archive/campaign-opt-out-semantics.md`.
- [x] `plans/BACKLOG.md` and `CHANGELOG.md` updated.
- [x] Full test suite (backend campaign/social unit tests + frontend checks + changelog test) green.
- [x] Ready for next task prioritization.
