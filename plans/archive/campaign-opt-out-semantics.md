# Plan: Campaign Opt-out Semantics (Explicit null vs Account Default)

- **Status**: Completed
- **Created**: 2026-11-18
- **Owner**: Agent
- **Target Branch**: main

## 1. Context & Objectives
In SupoClip, users can create campaigns with custom subtitle rules, video framing, clipping instructions, and social copy rules, and mark one campaign as their account default.

When creating a task:
- If `campaign_id` is omitted from the request body, the backend should apply the user's default campaign (if configured).
- If the user explicitly selects "No campaign" in the UI (which sends `"campaign_id": null`), this represents an intentional opt-out. The task must be created with no campaign (`campaign_id = None`), and no campaign preset rules or default campaign should be forced onto it.

Previously:
1. `_resolve_task_campaign` in `backend/src/api/routes/tasks.py` checked `if requested is None: default = get_default_campaign()`. Because `data.get("campaign_id")` returns `None` both when omitted and when explicitly set to `null`, explicit `null` was overridden by the user's default campaign.
2. `backend/src/services/social_content/generation.py` in `generate_for_clip` and `generate_for_task` checked `if not campaign: default_camp = get_default_campaign()` and called `update_task_fields(..., campaign_id=default_camp["id"])`. This silently overwrote the task's `campaign_id` in the database whenever social copy was generated on an opted-out task.
3. `export_campaign_clips_archive` in `backend/src/api/routes/tasks.py` fell back to `get_default_campaign` even when the task had no campaign.

This task establishes strict opt-out semantics across task creation, campaign resolution, social copy generation, and archive exports.

## 2. Requirements & Scope
- [x] Update `_resolve_task_campaign` in `backend/src/api/routes/tasks.py` to distinguish between omitted `campaign_id` and explicit `null`.
- [x] When `campaign_id` is omitted (`has_campaign_field=False`), fall back to the account's default campaign.
- [x] When `campaign_id: null` is explicitly passed (`has_campaign_field=True` and `requested is None`), return `None` (no campaign), even if the account has a default campaign.
- [x] Prevent `generate_for_clip` and `generate_for_task` in `backend/src/services/social_content/generation.py` from auto-assigning default campaigns or mutating `task.campaign_id` when `task.campaign_id` is `None`.
- [x] Prevent `export_campaign_clips_archive` in `backend/src/api/routes/tasks.py` from falling back to `get_default_campaign` when a task has no campaign attached.
- [x] Add comprehensive automated tests verifying explicit opt-out vs omitted default fallback across task creation and social content generation.

## 3. Architecture & Technical Design
- **Campaign Resolution (`tasks.py`)**:
  - `_resolve_task_campaign(db, user_id, requested, has_campaign_field=False)`
  - If `not has_campaign_field`: fetch user's default campaign ID or return `None`.
  - If `has_campaign_field and requested is None`: return `None` (explicit opt-out).
  - If `isinstance(requested, str)`: validate campaign exists and belongs to user (or raise 404).
  - Otherwise (empty string or non-string): raise 422 (`"campaign_id must be a campaign id or null"`).
- **Task Creation Route (`POST /tasks`)**:
  - Pass `has_campaign = "campaign_id" in data` to `_resolve_task_campaign`.
- **Social Content Generation (`generation.py`)**:
  - When `task.get("campaign_id")` is `None`, directly fall back to standard social rules (`"Standard Social"`) without querying or persisting `get_default_campaign`.

## 4. Implementation Steps
- [x] Step 1: Update `_resolve_task_campaign` and `create_task_route` in `backend/src/api/routes/tasks.py`.
- [x] Step 2: Remove default campaign auto-mutation in `backend/src/services/social_content/generation.py` and export fallback in `tasks.py`.
- [x] Step 3: Add unit tests for `_resolve_task_campaign` and task creation opt-out in `backend/tests/unit/test_campaign_validation.py` and `test_social_content_generation.py`.
- [x] Step 4: Run frontend and backend tests to verify regressions.
- [x] Step 5: Update `CHANGELOG.md` under `## 2026-11-18`.

## 5. Verification & Testing
- [x] Unit tests for `_resolve_task_campaign`:
  - `campaign_id` omitted with default campaign -> returns default campaign ID.
  - `campaign_id` omitted without default campaign -> returns None.
  - `campaign_id: None` with default campaign -> returns None.
  - `campaign_id: "valid-id"` -> returns valid ID.
  - `campaign_id: ""` or invalid -> raises 422.
- [x] Unit tests for `generate_for_clip` & `generate_for_task` with `campaign_id=None` -> uses Standard Social, leaves task untouched.
- [x] Lint & type checks (`make check`).
- [x] Changelog tests (`vitest run src/lib/changelog.test.ts`).

## 6. Changelog & Documentation
- [x] Record user-visible fix in `CHANGELOG.md`.
