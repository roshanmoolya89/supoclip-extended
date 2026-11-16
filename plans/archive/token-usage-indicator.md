# Plan: UI Token Indicator for Clip & Caption Generation

- **Status**: Completed
- **Created**: 2026-11-16
- **Completed**: 2026-11-16
- **Owner**: Agent
- **Target Branch**: main
- **Archived From**: `plans/active/token-usage-indicator.md`

## 1. Context & Objectives
When generating video clips via workflow planners and generating social captions (via batch or on-demand LLM calls), users and creators spend LLM tokens across multiple stages (outline analysis, clip drafting, critique/ranking, and social copy generation).
Previously, while `workflow_plan.stats` recorded token counts internally for workflow passes, this data was not surfaced cleanly in the UI, and batch social caption generation did not persist or return its token expenditure.

This plan introduced:
1. Capturing token expenditure during batch and single-clip caption generation in `SocialContentGenerationService` and updating the task's `workflow_plan.stats` (and returning it in caption responses).
2. A clear, responsive UI Token Indicator in the task details view (`frontend/src/app/tasks/[id]/page.tsx`) showing total tokens spent with a detailed breakdown (input vs output tokens, LLM calls, and per-stage stats).
3. Token usage visibility in caption generation workflows (`ClipPublishButton` / `clip-publisher.tsx`).

---

## 2. Requirements & Scope
- [x] **Backend Token Tracking for Social Captions**:
  - Captured `input_tokens` and `output_tokens` in `generate_batch_post_copy` and `generate_post_copy` via `result.usage`.
  - Persisted caption token usage into `task.workflow_plan.stats.stages["social_captions"]` and incremented `llm_calls`.
  - Included token usage in the response payload for caption generation.
- [x] **Frontend Helper & Formatting**:
  - Implemented token calculation helper in `frontend/src/lib/token-usage.ts` (aggregating total input/output tokens and stage breakdown).
  - Formatted token numbers cleanly (e.g. `1,420 tokens`, `14.2k tokens`).
- [x] **UI Token Indicator in Task View**:
  - Added a Token Usage pill/badge in `frontend/src/app/tasks/[id]/page.tsx` metadata bar (with icon, token count, and accessible tooltip breakdown).
  - Showed input tokens, output tokens, total calls, and stage-by-stage usage in the tooltip.
- [x] **Caption Flow Token Feedback**:
  - Reflected token expenditure when generating captions in `ClipPublishButton` / `clip-publisher.tsx`.
- [x] **Internationalization & Testing**:
  - Added localized strings across message dictionaries (`en`, `de`, `es`, `id`, `pt`, `zh`).
  - Unit tests for backend caption token tracking and frontend indicator rendering.

---

## 3. Architecture & Technical Design

### Backend
1. **`SocialContentGenerationService` (`backend/src/services/social_content/generation.py`)**:
   - `llm.run` returns `result`, which provides `_usage(result)` (`input_tokens`, `output_tokens`).
   - In `generate_batch_post_copy` and `generate_post_copy`, accumulated usage statistics via `_invoke_generator` passing `stats=task_stats`.
   - In `generate_for_task` and `generate_clip_content`, recorded accumulated caption tokens into the task's `workflow_plan` via `_merge_and_save_task_stats`.
2. **`SocialService.generate_caption` (`backend/src/services/social_service.py`)**:
   - Returned `{ ..., "tokens": { "input_tokens": ..., "output_tokens": ..., "total_tokens": ... } }`.

### Frontend
1. **Token Utilities (`frontend/src/lib/token-usage.ts`)**:
   - `extractTokenUsage(plan: WorkflowPlan | null | undefined): AggregatedTokenUsage | null`
   - `formatTokenCount(count: number): string`
   - `formatTokenNumber(count: number, locale?: string): string`
2. **Token Indicator Component (`frontend/src/components/token-indicator.tsx`)**:
   - Displays icon and formatted count.
   - Tooltip displays formatted summary: total tokens, prompt (input) vs generation (output) tokens, LLM calls, and breakdown by stage.
3. **Task Page (`frontend/src/app/tasks/[id]/page.tsx`)**:
   - Integrated `<TokenIndicator plan={plan} locale={locale} />` in task meta bar.

---

## 4. Implementation Steps
- [x] Step 1: Backend caption token tracking in `backend/src/services/social_content/generation.py` and `social_service.py`.
- [x] Step 2: Backend tests in `backend/tests/unit/test_social_content_generation.py`.
- [x] Step 3: Frontend token aggregation utilities and unit tests (`frontend/src/lib/token-usage.ts` & `frontend/src/lib/token-usage.test.ts`).
- [x] Step 4: Frontend UI Token Indicator component and integration in `frontend/src/app/tasks/[id]/page.tsx`.
- [x] Step 5: Translations in `messages/*/task.json`.
- [x] Step 6: Full verification (vitest, eslint, tsc --noEmit, changelog tests).

---

## 5. Verification & Testing
- [x] Backend tests for token accumulation during social caption generation in `test_social_content_generation.py`.
- [x] Frontend tests for token formatting, tooltip rendering, and edge cases in `token-usage.test.ts` and `token-indicator.test.tsx`.
- [x] Task page integration tests in `frontend/src/app/tasks/[id]/page.test.tsx`.
- [x] `cd frontend && ./node_modules/.bin/eslint src/` (0 errors, 0 warnings).
- [x] `cd frontend && ./node_modules/.bin/tsc --noEmit` (0 errors).

---

## 6. Changelog & Documentation
- [x] Added entry in `CHANGELOG.md` under "New".
- [x] Verified `frontend/src/lib/changelog.test.ts` passes (4/4 tests passing).
