# Campaign content: plan

**Status:** ✅ Completed (all phases 1–5 implemented, tested, and verified).

Per-campaign caption, description, hashtag and mention rules for clip publishing.
Mentions resolve per platform, and a "Publish All" review screen shows every clip and platform together.

Each phase ends with a handoff note in this folder (`handoff-phase-N.md`). To start a new session, read this file and the **latest** handoff note only.

## Requirements (agreed with the user)

- **Campaigns** are reusable rule sets kept in Settings → Campaigns. A campaign is a template: its rules never hold the post text itself.
- Post content (title, caption, hashtags, mentions) is **generated at clip generation time**, one row per clip × platform.
- Clips usually feature **other creators**, so mentions are those creators' handles. A handle differs per platform, for example `roshan@89` on YouTube and `roshan_89` on Instagram.
  - Mentions come from the **transcript only**. They are extracted once per task, before the clip content is generated. There is no web research.
  - When a handle can't be resolved for a platform, the content keeps a placeholder such as `{{mention.instagram}}`. That placeholder is listed in `unresolved`.
- **Platforms:** YouTube and Instagram get dedicated adapters first. TikTok keeps working through the generic path.
- **Default campaign:** when the user has a default, new tasks use it automatically. With no default, the user picks one explicitly. The create-screen picker remembers the last pick.
- **Stale content:** a rule change marks content that was already generated as `stale`. The UI then offers regeneration for one clip or in bulk.
- **Publish All review:** a matrix screen of clips × platforms. It opens **only from clip selection on the task page**. There is no toolbar button.

## Architecture

- `campaigns` table: `rules` JSONB, `platform_overrides` JSONB keyed by provider, `platforms` TEXT[], and `is_default`. A unique partial index allows at most one default per user.
- `clip_social_content` table: one row per (clip_id, provider), with `title`, `caption`, `hashtags[]`, `mentions` JSONB, `unresolved` JSONB, `warnings` JSONB and a `stale` flag.
- `tasks.campaign_id` and `social_posts.campaign_id`: foreign keys to `campaigns`, with `ON DELETE SET NULL`.
- **Migrations use two copies:** the backend SQL in `backend/src/migrations/sql/` plus a Prisma mirror in `frontend/prisma/migrations/`. Both must be safe to run again.
- Rule keys checked by `campaign_service._validate_rules`:
  - `hashtag_rules {required[], optional[], max_count}`
  - `caption_structure`, `title_rules`, `credits_line`, `mention_policy` and `tone`, each text of at most 2000 characters

## Phases

| # | Scope | Status |
|---|-------|--------|
| 1 | Schema, campaign library (CRUD API, Settings page) | ✅ done: see `handoff-phase-1.md` |
| 1b | Attach a campaign to a task (create-screen picker, task settings sheet, PATCH) | ✅ done: see `handoff-phase-1.md` |
| 2 | Creator mention service: transcript-only extraction, task-level mention profile, YouTube and Instagram adapter spec | ✅ done: see `handoff-phase-2.md` |
| 3 | Content generation service: pipeline hook after render, stale flagging, regenerate endpoints (per clip and bulk) | ✅ done: see `handoff-phase-3.md` |
| 4 | Publish integration: batch publish endpoint, matrix review screen, per-platform content in `clip-publisher.tsx` | ✅ done: see `handoff-phase-4.md` |
| 5 | Tests (pytest and Vitest), CHANGELOG, docs | ✅ done: see `handoff-phase-4.md` |

### Phase 2 detail (done)

Deviation: the job runs on `supoclip_ai` (the AI worker), not `supoclip_fast`. `supoclip_fast` has no worker, so jobs sent there never run.

1. New migration `backend/src/migrations/sql/2026MMDD_0001_task_creator_mentions.sql` plus a Prisma mirror. It adds `tasks.creator_mentions JSONB NOT NULL DEFAULT '{}'` and probably `creator_mentions_status VARCHAR(20)`.
2. `backend/src/services/creator_mention_service.py`:
   - Load the task transcript. Find out where it is stored, either per task or by combining clip transcripts.
   - Ask the configured LLM for JSON (use the existing LLM abstraction and don't add a new client). The JSON has the shape `{creators: [{name, role, handles: {youtube?, instagram?, tiktok?}, evidence}]}`.
   - Only accept handles that are literally spoken or shown in the transcript. If there is no evidence, return no handle.
   - Store the result on the task row.
3. Platform adapters in `backend/src/services/social_content/platforms.py` or similar:
   - Handle formatting: YouTube `@handle`, Instagram `@handle`. Instagram allows only `[A-Za-z0-9._]` up to 30 characters.
   - Caption and title length limits.
   - Hashtag limits: Instagram allows at most 30, YouTube at most 15 and only the first 3 appear above the title.
   - Placeholder fallback `{{mention.<provider>}}`.
4. Hook: enqueue extraction once per task on the `supoclip_fast` queue, after the clips render and before content generation (Phase 3). Find the existing post-render or finalization step in `backend/src/workers/`.
5. Unit tests for the adapters and for parsing and validating the LLM output, without network calls.

### Phase 3 detail (next)

Taken from the original planning session ("Understanding the codebase") and updated for what Phases 1 and 2 built. Content is always generated **per clip**: a campaign holds only rules. The inputs for one `clip_social_content` row are:

```
clip context (transcript segment, hook_title, scores)   ← from the clip
+ campaign rules + platform_overrides[provider]          ← the template
+ task-level mention profile (tasks.creator_mentions)    ← Phase 2, once per task
+ platform adapter spec (social_content/platforms.py)    ← limits and conventions
→ { title, caption, hashtags, mentions, unresolved, warnings }
```

1. **Generation service:** `backend/src/services/social_content/generation.py`. The original plan named it `services/social_content_service.py`. It moved into the package that Phase 2 created.
   - `generate_clip_content(task, clip, campaign, provider)`:
     - Merge `campaign.rules` with `platform_overrides[provider]`.
     - Build the prompt from the merged rules, the clip `text` and `hook_title`, the `resolve_mentions(provider, creators).texts` tokens and the platform limits.
     - Call the configured LLM through `workflows.llm.build_agent` and `llm.run` (no new client), with a structured output model.
     - Put required hashtags first. Then run `fit_content`, set `unresolved = find_placeholders(title + caption)`, and keep the `mentions` from `resolve_mentions`.
     - Return the structured `title/caption/hashtags/mentions/unresolved/warnings`.
   - Target platforms: `campaign.platforms`, or every entry in `SUPPORTED_PROVIDERS` when that list is empty. YouTube and Instagram get dedicated content. TikTok uses the generic spec.
   - Upsert each row with `CampaignRepository.upsert_clip_content`. The upsert sets `stale = false`.
2. **Pipeline hook:** content is generated after the clips render, without blocking renders.
   - Mention extraction already runs after the render (`workers/tasks.py` → `request_creator_mentions`).
   - Have `extract_task_creator_mentions` queue the content job when it finishes, whether the status is `completed`, `skipped` or `failed`. A failed extraction still generates content, using placeholders.
   - Run the job on **`supoclip_ai`**, not `supoclip_fast`, and register it in `workers/ai_worker.py`.
   - A task that gets a campaign later has no mention profile yet. Run `CreatorMentionService.extract_for_task` first.
3. **Workflow captions:** series parts already carry a `post_caption`. It lives in `workflows/series.py` and `workflows/schemas.py`, not `workflows/prompts.py` as originally planned. When the task has a campaign, feed the campaign rules into that prompt as well, or use `post_caption` as extra clip context. Either way, persist the result as per-platform rows.
4. **`generate_caption`** (`social_service.py:420`, `POST /social/captions`): its prompt forbids hashtags. Make that conditional on whether a campaign is attached, and route campaign tasks through the new service.
5. **Stale content:**
   - `CampaignService.update_campaign` already calls `CampaignRepository.mark_campaign_contents_stale` (Phase 1). Check that it fires on changes to `rules`, `platform_overrides` and `platforms`.
   - Never regenerate silently. The UI offers regeneration.
6. **Regenerate endpoints**, for both stale content and older tasks ("Generate captions" before the publish flow is opened):
   - one clip: `{clip_id, provider?}`
   - bulk: every clip of a task, optionally only the stale rows
   - The original plan said `POST /social/content/regenerate`. A task-scoped route such as `/tasks/{id}/social-content/regenerate` also works. Pick one, check ownership, and queue the work instead of running it in the request.
   - Also add a read endpoint that lists a task's `clip_social_content` rows. Phase 4 needs it.

### Phase 4 detail

**Backend**
1. `SocialService.create_post` (`social_service.py:446`):
   - When `caption` or `hashtags` are not supplied, default them from `clip_social_content[provider]`.
   - Without content, fall back to today's behaviour (`hook_title` / `clip.text`).
   - Save `campaign_id` on the post (the column exists from Phase 1).
2. New batch endpoint `POST /social/posts/batch` in `backend/src/api/routes/social.py`:
   - Body: a list of `{clip_id, social_account_id, title?, caption?, hashtags?, privacy_level?, scheduled_for?}`.
   - Validate each pair: ownership, account status, that the media exists, and the plan gate for scheduling. Then create and queue each post.
   - Return `accepted` or `failed` for each item. The batch is **never all-or-nothing**.
   - Optional `stagger_seconds` spreads scheduled posts to respect platform rate limits.
   - Reject or warn on items whose content still has unresolved `{{mention.*}}` placeholders.

**Frontend**
3. **Single publish sheet** (`frontend/src/components/clip-publisher.tsx`):
   - Replace the one shared caption with content for each account, pre-filled from that platform's generated row.
   - Add a Generate/Regenerate button per platform, and a stale badge.
4. **Publish All**, opened **only from clip selection on the task page** (no toolbar button):
   - Multi-select on the task grid: add an `onSelect` prop to `ClipTile` (`frontend/src/components/app/clip-wall.tsx`) and a floating batch bar like the one in `frontend/src/app/list/page.tsx`.
   - **Matrix review dialog** in the style of the `ClipFocus` `Dialog`, at `max-w-5xl`:
     - One row per clip × selected platform. Each row has editable title, caption, hashtags, visibility and schedule.
     - Inline warnings for unresolved `{{mention.*}}` placeholders, text over the length limit, rule conflicts and stale content.
     - A summary bar with "Publish all" and "Schedule all". Both call the batch endpoint, then track each row as accepted or failed using the `submissions` map pattern from `clip-publisher.tsx`.
5. Add `creator_mentions` and the generated content to `TaskDetails` in `frontend/src/app/tasks/[id]/page.tsx`.
6. All new strings go in the `social` i18n namespace (`frontend/messages/*/social.json`) in all 6 languages. In ICU, write literal braces quoted: `'{{mention.instagram}}'`.

### Phase 5 detail

- Backend pytest:
  - campaign CRUD
  - mention extraction parsing (done in Phase 2)
  - prompt assembly for content generation, with a mocked LLM
  - batch endpoint validation and partial failure
  - `create_post` defaulting from generated content
- Frontend Vitest: validation logic of the review screen, and the per-account pre-fill.
- Playwright:
  - the Publish All happy path, plus the path that shows placeholder warnings
  - Put these in `e2e/` and the mocked `test:polish` config.
- A `CHANGELOG.md` entry, then run `cd frontend && pnpm exec vitest run src/lib/changelog.test.ts`.

## Hard-won gotchas

- **Migration runner splits on `;`** (`backend/src/database.py` `init_db`). Never put a semicolon inside a SQL comment.
- **No local Python environment.** Run backend code in Docker:
  `cat script.py | docker exec -i -e PYTHONPATH=/app supoclip-backend /app/.venv/bin/python -`
  Tests are not in the runtime image, so pipe them in through stdin.
- **Signed backend auth for curl:**
  - headers `x-supoclip-user-id`, `x-supoclip-ts` and `x-supoclip-signature`
  - `x-supoclip-signature` = HMAC-SHA256(`BACKEND_AUTH_SECRET`, `"{user_id}:{ts}"`) in hex
  - the secret is in the container env: `docker exec supoclip-backend env | grep BACKEND_AUTH_SECRET`
- `TaskRepository.create_task` requires a positive `source_duration_seconds`, because `charged_duration` raises otherwise.
- **`supoclip_fast` has no worker.** Short model jobs go to `supoclip_ai` and are registered in `backend/src/workers/ai_worker.py`.
- **Task transcript** lives in `task_processing_checkpoints.payload->>'transcript'` (timestamped `[mm:ss - mm:ss] Speaker X: ...` lines). The fallback is the joined `generated_clips.text`.
- **Running unit tests in Docker:** `docker cp backend/tests supoclip-backend:/app/tests`, then `docker exec -w /app -e PYTHONPATH=/app supoclip-backend /app/.venv/bin/python -m pytest -q --no-cov tests/unit/<file>`. Remove `/app/tests` afterwards.
- **Frontend proxies:** the backend `/campaigns/*` routes are reached through `/api/campaigns/*`. The bare list route needs its own `src/app/api/campaigns/route.ts`.
- **Name collision:** `tasks.caption_template` is the burned-in subtitle style. The legacy `campaign_style: "misfitz"` is a render preset. Neither is related to the campaign **rules** built here.
- `clip-publisher.tsx` lives at `frontend/src/components/`, and the social settings are at `/settings/social`.
- **ICU messages:** literal braces must be quoted, for example `'{{mention.instagram}}'`.
- **Changelog:**
  - Every user-visible change needs an entry in `CHANGELOG.md`.
  - Run `cd frontend && pnpm exec vitest run src/lib/changelog.test.ts` after editing it.
  - Each date heading must appear only once.
