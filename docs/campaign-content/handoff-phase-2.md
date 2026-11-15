# Handoff: Phase 2 (creator mentions and platform adapters)

Status: **done and tested in Docker**. Phase 1 and Phase 2 work are both still **uncommitted** on the current branch.

## What exists now

### Database
- `backend/src/migrations/sql/20261115_0002_task_creator_mentions.sql` adds two columns to `tasks`:
  - `creator_mentions JSONB NOT NULL DEFAULT '{}'`
  - `creator_mentions_status VARCHAR(20)`: NULL until requested, then `pending`, `completed`, `failed` or `skipped`
- Prisma mirror: `frontend/prisma/migrations/20261115130000_add_task_creator_mentions/migration.sql` and `schema.prisma`. `prisma validate` passes.
- ORM: `Task.creator_mentions` and `Task.creator_mentions_status` in `backend/src/models.py`.
- Profile shape:
  ```json
  {"creators": [{"name": "Roshan", "role": "host|guest|featured|mentioned",
                 "handles": {"instagram": "roshan_89"}, "evidence": "verbatim quote"}],
   "transcript_source": "checkpoint|clips|none", "extracted_at": "ISO-8601"}
  ```
  `handles` holds only the platforms that were verified. Handles are bare, with no `@`.

### Backend
- `backend/src/repositories/task_repository.py`:
  - `set_creator_mentions_status(db, task_id, status)`
  - `save_creator_mentions(db, task_id, mentions, status)`
  - `get_task_by_id` now returns `creator_mentions` and `creator_mentions_status`. That makes them part of `GET /tasks/{id}` for owners and admins. Public share links use a whitelist and don't get them.
- `backend/src/services/social_content/platforms.py` (adapters):
  - `get_platform(provider)` returns `YOUTUBE`, `INSTAGRAM`, or a generic spec (TikTok and anything else).
  - `normalize_handle(provider, raw)` strips `@` and profile URLs, then validates the handle:
    - Instagram: `[A-Za-z0-9._]{1,30}`, with no leading, trailing or doubled `.`
    - YouTube: `[A-Za-z0-9_.-]{3,30}`
    - TikTok: `[A-Za-z0-9._]{2,24}`
  - `format_mention` returns `@handle`. `mention_placeholder` returns `{{mention.<provider>}}`. `find_placeholders(text)` lists the tokens in a text.
  - `resolve_mentions(provider, creators)` returns `MentionResolution(mentions={name: "@h"|None}, texts=[...], unresolved=[...])`.
  - `fit_content(provider, title=, caption=, hashtags=)` returns `FittedContent(title, caption, hashtags, warnings)`:
    - Hashtags are cleaned and deduped. The cap is Instagram 30 and YouTube 15. YouTube reserves one slot for the `#Shorts` its publisher appends.
    - The YouTube title is capped at 100 characters, and `<>` is removed from the title and caption (the Data API rejects them). Instagram and generic have no title (`None`).
    - The caption budget leaves room for the hashtag line that `social.base.build_caption` appends at publish time. A trim never cuts a `{{...}}` placeholder in half.
    - `warnings` is a list of `{code, ...}`. The codes are `hashtags_trimmed`, `title_trimmed`, `title_missing`, `title_characters_removed`, `caption_trimmed` and `caption_characters_removed`.
  - `featured_hashtags(provider, tags)` returns YouTube's first 3 (the ones shown above the title). Phase 3 should put the required tags first.
  - The limits are imported from `social/youtube.py`, `social/instagram.py` and `social/tiktok.py`, so publishing and generation can't drift apart.
- `backend/src/services/creator_mention_service.py`:
  - `load_task_transcript(db, task_id)` returns `(text, source)`. It reads the checkpoint transcript first, then falls back to the joined clip texts.
  - `prepare_transcript` strips the `[mm:ss - mm:ss]` prefixes. Above 150k characters it keeps the first and last halves.
  - `extract_creators(transcript)` uses `workflows.llm.build_agent(CreatorExtraction, SYSTEM_PROMPT, structural=False)` and `llm.run`. That is the configured `LLM`, with the shared retry and timeout logic. No new client was added.
  - `validate_extraction(extraction, transcript)` is pure and does the following:
    - It keeps a handle only if the handle is valid for its platform, the evidence quote is literally in the transcript, and the handle appears as a whole token, either written or spelled out (for example "mira underscore makes").
    - Rejected handles are returned in `rejected` with a reason (`invalid_handle`, `no_evidence` or `not_in_transcript`). They are logged as a count only, never stored.
    - A creator with no surviving handle is kept only if their name is in the transcript.
    - Duplicate names are merged, at most 12 creators are kept, and unknown roles become `featured`.
  - `CreatorMentionService(db, extractor=...).extract_for_task(task_id, force=False)`:
    - It skips tasks already `completed` unless `force` is set.
    - With no transcript the status becomes `skipped`. A model error becomes `failed`, and only the exception type is logged. It never raises for model errors.
  - `request_creator_mentions(db, task_id, queue=None)`:
    - It runs only for tasks that have a `campaign_id` and are not yet `completed`.
    - It sets the status to `pending` and enqueues `extract_task_creator_mentions` on **`supoclip_ai`** with `_job_id=creator_mentions:{task_id}`. A duplicate job is tolerated.
  - `extract_task_creator_mentions(ctx, task_id)` is the ARQ job. It loads the runtime settings (the admin LLM keys) first.
- `backend/src/workers/ai_worker.py` registers the job with `max_tries=1`, `keep_result=0` and a 180 s timeout.
- `backend/src/workers/tasks.py`: once `process_task` succeeds, `process_video_task` calls `_request_creator_mentions(db, task_id)`. That runs after the clips render and the task is marked completed. Errors are logged and rolled back, and never fail the task.

### Tests
- `backend/tests/unit/test_social_content_platforms.py` (16 tests) and `backend/tests/unit/test_creator_mention_service.py` (19 tests). Neither makes network calls, and the DB is mocked.
- In-container run: these 35 tests plus `test_campaign_validation.py` gave **43 passed**.
- Regression run: the AI edit, queue delay, worker, export and cron tests gave 68 passed and 1 failed. The failure is `test_cron_worker::test_a_pending_cron_id_is_not_enqueued_twice`, which needs Redis on 127.0.0.1 inside the container. That is an environment problem, not this change.

## Verification done
- The migration applies through `init_db`.
- Live smoke test (`$TMPDIR/opencode/smoke_mentions.py`, not in the repo) against a real task with a checkpoint transcript, using the configured Gemini model:
  - The extraction returned 7 creators with roles, and status `completed` was stored.
  - The transcript contains no handles, so every handle was correctly empty.
  - The row was reset afterwards.
- `AIWorkerSettings.functions` lists `ai_edit_job` and `extract_task_creator_mentions`.

## Decisions and deviations
- **Queue:** the job runs on `supoclip_ai`, not `supoclip_fast`, because `supoclip_fast` has no worker (see `clip_export_service.py` near line 331). The AI worker is network-bound with `max_jobs` 16 and runs in the default Compose set.
- **Only tasks with a campaign are extracted.** That saves a model call on tasks that won't generate content. A task that gets a campaign later (`PATCH /tasks/{id}`) still has status NULL. Phase 3 must call `CreatorMentionService.extract_for_task` inline, or `request_creator_mentions`, before generating content when the status is not `completed`.
- **YouTube handle rules are strict.** The PLAN example `roshan@89` is not a valid YouTube handle, so it is rejected.
- **No CHANGELOG entry.** Nothing is visible to users yet. The Phase 3 or 4 entry should cover tagging creators.

## Loose ends
- `TEMP_DIR/smoke_campaigns.py` from Phase 1 is still untracked. Delete it or move it.
- `frontend/src/app/tasks/[id]/page.tsx` `TaskDetails` doesn't type `creator_mentions` yet. Add it in Phase 4 when the review screen needs it.
- Suggested commit for this phase: `feat(backend): extract creator mentions from task transcripts`.

## Start Phase 3 here
Read `PLAN.md` § "Phase 3 detail" (the full steps) and this note. In short:
1. The generation service goes in `backend/src/services/social_content/generation.py`, next to `platforms.py`. For each clip × platform (the campaign's `platforms`, or every `SUPPORTED_PROVIDERS` entry when that list is empty), it should:
   - merge `campaign.rules` with `platform_overrides[provider]`
   - make one LLM call (via `workflows.llm.build_agent`) that receives the clip `text` and `hook_title`, the rules, and the `resolve_mentions(...).texts` tokens
   - run `fit_content` on the result
   - store `unresolved = find_placeholders(caption + title)`
   - upsert the row with `CampaignRepository`, which Phase 1 already wrote
2. Chain generation after extraction. The simplest option is to have `extract_task_creator_mentions` enqueue the content job when it finishes, whether the status is `completed`, `skipped` or `failed`. A `failed` extraction should still generate content, using placeholders.
3. Stale flagging: `CampaignService.update_campaign` already calls `CampaignRepository.mark_campaign_contents_stale` (Phase 1). Check that it fires on changes to `rules`, `platform_overrides` and `platforms`, and that regenerating a row clears `stale`.
4. Regenerate endpoints for one clip and in bulk, under `/tasks/{id}/social-content`.
