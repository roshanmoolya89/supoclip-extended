# Handoff: Phase 3 (content generation service, pipeline hook, stale flagging, regenerate endpoints)

Status: **done and tested in Docker**. Work for Phases 1, 2, and 3 is currently uncommitted on the branch.

## What exists now

### Backend Services & Adapters
- `backend/src/services/social_content/generation.py`:
  - `GeneratedPostCopy` Pydantic model (`title: str`, `caption: str`, `hashtags: List[str]`) for structured LLM output via `workflows.llm.build_agent` and `llm.run`.
  - `POST_COPY_SYSTEM_PROMPT`: enforces campaign rules, verbatim facts from clip, no hallucinated handles, and platform constraints.
  - `merge_campaign_rules(rules, overrides, provider)`: combines base campaign rules with per-platform overrides (`caption_structure`, `title_rules`, `credits_line`, `mention_policy`, and merges `hashtags`).
  - `build_generation_prompt(clip, merged_rules, provider, mention_tokens)`: formats clip transcript, headline/hook, workflow `post_caption` / episode context, campaign rules, and creator mention tokens/placeholders into the LLM prompt.
  - `assemble_and_fit_content(copy, provider, merged_rules, resolution)`:
    - Required campaign hashtags first, then model-generated, then optional tags.
    - Runs platform adapter `fit_content` (trims caption budget leaving room for publisher hashtag line, strips forbidden chars, enforces YouTube 100 char title / 15 tags / Shorts tag reservation, Instagram 2200 char / 30 tags).
    - Detects unresolved placeholder tokens (`{{mention.<provider>}}`) via `find_placeholders`.
    - Preserves `mentions` mapping from `resolve_mentions`.
  - `SocialContentGenerationService(db, generator=generate_post_copy)`:
    - `generate_clip_content(task, clip, campaign, provider)`: generates, fits, and upserts row into `clip_social_content` via `CampaignRepository.upsert_clip_content` (resets `stale = False`).
    - `generate_for_clip(user_id, *, task_id, clip_id, provider)`: on-demand generation for a single clip. Runs `CreatorMentionService.extract_for_task` if task mentions have not been extracted yet.
    - `generate_for_task(task_id, *, clip_id=None, provider=None, stale_only=False)`: processes clips × target platforms (`campaign.platforms` or `SUPPORTED_PROVIDERS`). Respects `stale_only` flag.
  - `generate_task_social_content(ctx, task_id, clip_id=None, provider=None, stale_only=False)`: ARQ worker job on queue `supoclip_ai`.
  - `request_social_content_generation(db, task_id, *, clip_id=None, provider=None, stale_only=False, queue=None)`: enqueues background job on `supoclip_ai`.
- `backend/src/services/social_content/__init__.py`: exports generation and platform classes/functions.

### Pipeline Hook & Worker Wiring
- `backend/src/services/creator_mention_service.py`:
  - In `extract_task_creator_mentions`: calls `request_social_content_generation(db, task_id)` when mention extraction completes (whether status is `completed`, `skipped`, or `failed`).
- `backend/src/workers/tasks.py`:
  - In `_request_creator_mentions`: calls `request_creator_mentions(db, task_id)`; if already completed/skipped, calls `request_social_content_generation(db, task_id)` directly.
- `backend/src/workers/ai_worker.py`:
  - Registered `generate_task_social_content` in `AIWorkerSettings.functions` with `SOCIAL_CONTENT_TIMEOUT_SECONDS = 300`, `max_tries = 1`, `keep_result = 0`.

### API Routes
- `backend/src/services/social_service.py`:
  - `generate_caption`: when `task.get("campaign_id")` is present, routes through `SocialContentGenerationService.generate_for_clip`, returning `{caption, title, hashtags}` according to campaign rules and persisting the row. Legacy fallback remains active for tasks without a campaign.
- `backend/src/api/routes/tasks.py`:
  - `GET /tasks/{task_id}/social-content`: lists `clip_social_content` rows for the task, with optional query filters `clip_id` and `provider`. Verifies task ownership.
  - `POST /tasks/{task_id}/social-content/regenerate`: enqueues content generation for a clip, stale rows, or the entire task. Accepts body `{clip_id, provider, stale_only}`. Verifies task ownership and presence of `campaign_id`.

## Verification Done
- Unit tests in Docker container (`supoclip-backend`):
  - `tests/unit/test_social_content_generation.py`: 12 passed
  - `tests/unit/test_social_content_platforms.py`: 16 passed
  - `tests/unit/test_creator_mention_service.py`: 23 passed
  - `tests/unit/test_campaign_validation.py`: 8 passed
  - Total: **59 passed in 0.27s**
  - Full `tests/unit/test_social_service.py`: **75 passed**

## Start Phase 4 Here
See `docs/campaign-content/PLAN.md` § "Phase 4 detail":
1. Backend:
   - Update `SocialService.create_post` (`social_service.py:446`) to default caption and hashtags from `clip_social_content[provider]`, and save `campaign_id` on `social_posts`.
   - Implement `POST /social/posts/batch` in `backend/src/api/routes/social.py` (validate each pair, schedule support, staggered delay, never all-or-nothing, return accepted/failed map).
2. Frontend:
   - Update single publish sheet `frontend/src/components/clip-publisher.tsx` with per-platform pre-filled copy, regenerate button, and stale badge.
   - Implement matrix review dialog opened from clip selection on task page (`ClipTile` `onSelect`, batch floating bar, multi-platform review matrix).
   - i18n messages in `frontend/messages/*/social.json`.
