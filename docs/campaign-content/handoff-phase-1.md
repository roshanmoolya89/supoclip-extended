# Handoff: Phase 1 and 1b (campaign library and task attachment)

Status: **done and smoke-tested in Docker**. All work is **uncommitted** on the current branch.

## What exists now

### Database
- `backend/src/migrations/sql/20261115_0001_campaign_content.sql` creates:
  - the `campaigns` and `clip_social_content` tables
  - the `tasks.campaign_id` and `social_posts.campaign_id` foreign keys
- Prisma mirror:
  - `frontend/prisma/migrations/20261115120000_add_campaigns_and_clip_content/migration.sql`
  - `frontend/prisma/schema.prisma`
- ORM models: `backend/src/models.py` (`Campaign`, `ClipSocialContent`, and `Task.campaign_id`).

### Backend
- `backend/src/repositories/campaign_repository.py`: CRUD for campaigns and `clip_social_content`, including the stale-marking helpers.
- `backend/src/services/campaign_service.py`:
  - `CampaignService` and `CampaignError` (which carries `status_code`)
  - `_validate_rules` checks the rule keys
  - `platforms` must be a subset of `SUPPORTED_PROVIDERS`
  - the old default is demoted before a new default is written, because of the unique partial index
  - methods: `get_campaign`, `get_default_campaign`, `create_campaign`, `update_campaign`, `set_default_campaign`
- `backend/src/api/routes/campaigns.py` defines the routes below and is mounted in `main.py`:
  - `GET /campaigns` returns `{campaigns, default_id}`
  - `POST /campaigns`
  - `PATCH /campaigns/{id}`
  - `DELETE /campaigns/{id}`
  - a separate endpoint to set the default
- `backend/src/repositories/social_repository.py`: `campaign_id` is included in the post columns, the updatable whitelist and the INSERT.
- `backend/src/api/routes/tasks.py`:
  - `_resolve_task_campaign(db, user_id, requested)`:
    - `campaign_id` absent from the body → the user's default campaign (or none)
    - explicit `null` → no campaign
    - an unknown id → 404
  - `POST /tasks/` passes `campaign_id` through to the task.
  - `PATCH /tasks/{id}` now accepts `title` and/or `campaign_id` (`null` detaches). An empty body returns 400.
- `backend/src/repositories/task_repository.py`:
  - `create_task(..., campaign_id=)` covers both INSERT variants.
  - `set_task_campaign(db, task_id, campaign_id)` is new.
  - `campaign_id` is included in both the detail and the list serializers.
- `backend/src/services/task_service.py`: `create_task_with_source(..., campaign_id=)`.
- Unit tests: `backend/tests/unit/test_campaign_validation.py` (8 passed in-container).

### Frontend
- `frontend/src/lib/campaigns.ts`: the `Campaign` type and the hashtag parsing helpers.
- `frontend/src/app/settings/campaigns/page.tsx`: the campaign CRUD UI. Its BFF proxy is under `src/app/api/campaigns/` (the list route plus a catch-all).
- The nav entry is in `src/components/app/app-shell.tsx`. The i18n strings are `messages/*/campaigns.json` and `shell.json` in all 6 languages.
- `frontend/src/components/home-app.tsx`, create screen:
  - A "Caption campaign" section in `ComposerSettings` is shown only when the user has campaigns.
  - The pick is remembered in `createSettings.campaignId`, then checked against the current list. If it no longer exists, the screen falls back to `default_id`.
  - The create request sends `campaign_id` (possibly `null`) only when the user has campaigns.
- `frontend/src/lib/create-settings.ts`: `campaignId` was added to `CreateSettings` and its parser.
- `frontend/src/app/tasks/[id]/page.tsx`:
  - `TaskDetails.campaign_id` was added.
  - The settings sheet has a campaign Select. Campaigns are loaded the first time the sheet opens.
  - Apply sends a separate `PATCH /api/tasks/{id}` with `{campaign_id}` after the `/settings` POST.
- i18n: `home.campaignRules.*` and `task.campaign`, `campaignNone`, `campaignDefault` and `campaignHint` in all 6 languages.
- `CHANGELOG.md` 2026-11-15 has two **New** entries.
  - A duplicate `2026-11-12` heading was also merged, which makes `changelog.test.ts` pass again (4/4).

## Verification done
- `tsc --noEmit` and ESLint report no problems on the changed files, and the messages JSON is valid.
- Docker: the migration applies, and the Phase 1 service and HTTP smoke tests pass (`TEMP_DIR/smoke_campaigns.py`).
- Phase 1b HTTP tests with signed headers:
  - PATCH attach: 200, and GET then shows the id
  - PATCH `null` detaches
  - a made-up id returns 404
  - title and campaign together: 200
  - an empty body returns 400
  - a create with a made-up campaign returns 404 before anything is enqueued
- Phase 1b checks run inside the container:
  - `create_task(campaign_id=)` stores the column
  - `_resolve_task_campaign` returns none without a default and the default otherwise, and accepts an explicit id
  - `set_task_campaign(None)` works
- The smoke rows were deleted.

## Loose ends
- `TEMP_DIR/` at the repo root is untracked and holds only `smoke_campaigns.py`. Either delete it or move it into `backend/tests/`. Don't commit it as is.
- The frontend Docker image has not been rebuilt. To see the UI, run `docker compose up -d --build frontend` or `cd frontend && pnpm run dev`.
- Nothing is committed yet. A suggested commit split:
  1. `feat(backend): campaigns schema and API`
  2. `feat(frontend): campaigns settings page`
  3. `feat: attach campaign to tasks`

## Start Phase 2 here
Read `docs/campaign-content/PLAN.md` § "Phase 2 detail". These were not explored yet because the explore subagent hit a usage limit:
1. Where the transcript of a task is stored or fetched (per task or per clip), and the exact function that returns it.
2. The existing LLM abstraction for JSON output: the module, the signature, how the provider is selected, and one example call site.
3. The `supoclip_fast` queue worker:
   - how jobs are enqueued and registered
   - the post-render, once-per-task step to hook into (in `backend/src/workers/`)
4. Where `SUPPORTED_PROVIDERS` is defined in the backend, plus the frontend list of platforms.

At the end of Phase 2, write `docs/campaign-content/handoff-phase-2.md` in the same format.
