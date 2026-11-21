# Plan: Post-Merge Campaign Regression Alignment

- **Status**: Completed
- **Created**: 2026-11-17
- **Completed**: 2026-11-17
- **Owner**: Agent
- **Target Branch**: main

## 1. Context & Objectives
`origin/main` (commit `2232b76`) was merged into the campaign branch as `5a3b0ee`. The
merge is textually clean and the migrations do not collide, but the combined code
left a set of behavioural and test regressions: the campaign side changed the
`_create_task` flow, the caption templates, the social platform specs, and the
worker layout, while upstream added stricter source/billing preflight tests. The
result was 13 failing backend unit tests — a mix of real defects and stale
expectations.

The objective is to make the merged tree coherent and, above all, make the task
creation → generation path fail-safe:

1. A rejected source or an invalid `clip_length` must be rejected **before** any
   database write, minute charge, download, or enqueue, and must return the
   documented status code.
2. A retry must never silently return a task created for a different campaign.
3. The studio preview must render the same caption look that generation renders.
4. The backend unit suite must be green apart from failures caused by the local
   (Rosetta/ffmpeg) environment, which fail identically before the merge.

---

## 2. Decisions (and why)

| # | Question | Decision | Rationale |
|---|---|---|---|
| 1 | Explicit `clip_length: null` / invalid value | **422**, never a silent fallback | A caller that asks for a preset we cannot render is a client error. Silently substituting `auto` bills minutes for a job the caller did not request. Only an **absent** key or the explicit `"auto"` preset defers to the campaign default. |
| 2 | Source validation vs. campaign resolution order | **Validate the source first** (pure string check), then campaign/dedupe/billing | Unsupported links must not charge minutes or create a task, and the route must stay callable without a real DB (unit tests pass `db=None` or a stub). Local paths keep the historic **404**; rejected `http(s)` stream URLs stay **422**. |
| 3 | `campaign_id` in the dedupe/idempotency fingerprint | **Included**, using the *requested* value | Different campaigns produce different tasks, so a reused `Idempotency-Key` with another campaign must be a `409`, and an upload retry under another campaign must not return the first task. Hashing the requested (not resolved-default) value keeps a plain retry stable when the account's default campaign changes underneath it. |
| 4 | `_resolve_task_campaign` without a DB | **Tolerates `db=None`** | The upstream route is unit-tested without a database. With no DB there is no campaign to validate, so the requested id is passed through unvalidated and no campaign rules apply. |
| 5 | Creator mention extraction for tasks without a campaign | **Extract for every finished task** | Campaign commit `f36d9b7` deliberately removed the `not task.get("campaign_id")` guard: the composer can attach a task to a campaign *after* generation, so extraction must already exist. Stale docstring/test to update. |
| 6 | AI worker placement | **Embedded in `run_workers.py`** (`AI_WORKER`, `EMBED_AI_WORKER`) | Intentional campaign-side fix: creator-mention and AI-edit jobs must not queue behind renders. Test contract to update; assert queue isolation. |
| 7 | TikTok platform spec | **Dedicated spec** | Campaign platform expansion gave TikTok its own handle/caption rules. The generic-spec test and the module docstring are stale; the dead `_TIKTOK_HANDLE_RE` alias should go. |
| 8 | `hormozi` caption font | **Revert to `THEBOLDFONT`** | Local commit `a9deba9` changed a shared user-facing template to `Montserrat-Variable-wght`. `Montserrat` is not in `EDITOR_FONTS` (`CaptionStyle.font`), so the studio silently falls back to `TikTokSans-Regular` while generation renders Montserrat — preview ≠ render, and the upstream editor test encodes `THEBOLDFONT`. Misfitz keeps its own `misfitz_campaign` template. |
| 9 | Tests that need an LLM key / sqlite columns | **Make hermetic** | `test_generate_more_clips.py` patches the analysis call but still builds a real agent (needs `GOOGLE_API_KEY`); the billing sqlite fixture predates `tasks.campaign_id`. Unit tests must not depend on host env or a stale schema. |
| 10 | `campaign_style: "misfitz"` legacy path | **Keep** | Backwards compatibility for older clients; the UI no longer offers it, but removing it would break already-installed builds. |

---

## 3. Implementation Steps (completed)
- [x] `backend/src/api/routes/tasks.py`
  - [x] Hoist `determine_source_type` above campaign resolution, keeping the 422/404 mapping; remove duplicate block from billing section.
  - [x] Strict `clip_length`: validate whenever the key is present; defer to the campaign only for an absent key or `"auto"`.
  - [x] Tolerate `db=None` in `_resolve_task_campaign` and campaign fetch.
- [x] `backend/src/caption_templates.py`: `hormozi.font_family` back to `THEBOLDFONT`.
- [x] `backend/src/services/creator_mention_service.py`: docstring describes extraction for every finished task.
- [x] `backend/src/services/social_content/platforms.py`: docstring lists TikTok as dedicated; remove dead `_TIKTOK_HANDLE_RE`.
- [x] `backend/tests/unit/test_creator_mention_service.py`: split into "already done" (skip) and "no campaign" (extract).
- [x] `backend/tests/unit/test_cron_worker.py`: expect `AI_WORKER` and assert its queue is distinct.
- [x] `backend/tests/unit/test_billing_allowance.py`: sqlite `tasks` DDL gains `campaign_id`.
- [x] `backend/tests/unit/test_social_content_platforms.py`: TikTok dedicated spec + generic-spec coverage for unknown platforms.
- [x] `backend/tests/unit/test_generate_more_clips.py`: fake agent so the tests need no LLM key.

---

## 4. Verification
- [x] Targeted: `test_billing_allowance`, `test_creator_mention_service`,
  `test_cron_worker`, `test_editor_service`, `test_generate_more_clips`,
  `test_social_content_platforms`, `test_source_submission`,
  `test_task_duration_preflight` (143 passed).
- [x] Integration: `tests/integration/test_task_idempotency.py` against `supoclip_test` (11 passed).
- [x] Frontend: `vitest run src/components/home-app.test.tsx src/lib/changelog.test.ts` (52 passed).
- [x] Backend restart and migration application verified.

---

## 5. Follow-ups (Stashed in Backlog)
- Advanced Campaign Analytics (virality & engagement aggregated by campaign).
- Multi-Account Campaign Scheduling (staggered publishing & conflict prevention).
- Editor font lookup for `Montserrat-Variable-wght`.
- Formalize `campaign_id: null` product semantics.
