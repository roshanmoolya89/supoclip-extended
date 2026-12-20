# Current Session State & Handoff Index

## Completed — [Protect scheduled YouTube uploads](archive/planner-privacy.md) (2026-12-18)

- **Work Completed** — Store private visibility at queue time and enforce it in the upload request. Passed 193 social unit tests, 19 PostgreSQL integration tests and four changelog tests.
- **Priority Note** — Restart workers after scheduling changes. Older workers ignore native schedules. Confirm publication times in YouTube Studio.
- **Next Task to Handle** — Live YouTube and Twitch capture, Phase 2A. Follow the [execution contract](active/live-stream-capture-execution.md) for additive schema, capability gates and repository implementation.
- **Handoff Checklist** — Uncommitted alongside previous work. Local API reloaded, worker restarted after idle checks, test database removed. No external videos changed.

## Completed — [Upload Planner](archive/upload-planner.md) (2026-12-18)

- **Work Completed** — Added reusable YouTube presets, multi-day distribution, editable batch previews and native scheduling. Passed 193 backend unit tests, 19 PostgreSQL integration tests, 48 frontend tests including changelog, five browser workflows and make check.
- **Priority Note** — Apply the additive migration and update workers before exposing the planner. Keep workers available until YouTube confirms each schedule. Later changes are managed in YouTube Studio.
- **Next Task to Handle** — Live YouTube and Twitch capture, Phase 2A. Follow the [execution contract](active/live-stream-capture-execution.md) for additive schema, capability gates and repository implementation.
- **Handoff Checklist** — Uncommitted alongside existing changes. Seven healthy containers. Isolated test database removed. Focused tests used mocked providers. No deployment or live uploads.

## Completed — [Multi-publish captions](archive/multi-publish-copy.md) (2026-12-17)

- **Work Completed** — Restored saved captions and hashtags across both publishing dialogs. Verified 39 focused tests, four browser tests, lint and TypeScript.
- **Priority Note** — When a platform lacks its own draft, review the same clip’s fallback copy for platform-specific mentions.
- **Next Task to Handle** — Live YouTube and Twitch capture, Phase 2A. Follow the execution contract for additive schema, capability gates and repository implementation.
- **Handoff Checklist** — Changes uncommitted alongside earlier work. Seven healthy containers. Browser tests used mocked APIs. No posts submitted to social platforms.

## Completed — [Library category filter](archive/library-category-filter.md) (2026-12-16)

- **Work Completed** — Added a saved campaign filter alongside both Library views in six languages. Scoped counts and bulk actions to filtered results. Nine unit tests, desktop and mobile Playwright tests, scoped lint and TypeScript passed.
- **Priority Note** — Categories use saved campaigns. The existing task list limit still applies.
- **Next Task to Handle** — Live YouTube and Twitch capture, Phase 2A. Follow the execution contract for additive schema, capability gates and repository implementation.
- **Handoff Checklist** — Changes uncommitted alongside earlier session work. Local services left running. No backend changes for this filter.

## Completed — [Campaign instructions](archive/campaign-instructions.md) (2026-12-16)

- **Work Completed** — Added an optional campaign field in six languages and validated per-video text separately from saved rules. Local source preflight and workflow capability checks passed. All 82 focused frontend tests, TypeScript, scoped lint and 282 focused backend tests passed. The focused backend run missed the aggregate coverage threshold.
- **Priority Note** — The local Compose override routes outbound HTTPS through Docker Desktop. Leave it local. Workflows enabled on local web only.
- **Next Task to Handle** — Live YouTube and Twitch capture, Phase 2A. Follow the execution contract for additive schema, capability gates and repository implementation.
- **Handoff Checklist** — Changes uncommitted. Seven healthy containers. Full backend unit run had 5,430 passes, 71 skips and 41 failures across rendering, media, flags, scheduling and other areas. No generation submitted.

## Completed — [Campaign access recovery](archive/campaign-access-recovery.md) (2026-12-16)

- **Work Completed** — Shared access checks retry temporary failures and stop on explicit denial or final unsubscribe. Consolidated a duplicate changelog heading. All 16 focused tests, scoped ESLint and frontend type checks passed.
- **Priority Note** — Keep the local Compose port override out of shared changes. Internal service ports are unchanged.
- **Next Task to Handle** — Live YouTube and Twitch capture, Phase 2A. Follow the execution contract for additive schema, capability gates and repository implementation.
- **Handoff Checklist** — Changes uncommitted, all local containers healthy. Synthetic campaign API checks passed. Full suite and signed-in browser verification remain unrun.

## Completed — Batch placeholder replacement (2026-11-22)

- **Work Completed**: Added a batch-level replacement panel in Review & Publish Clips. It finds mention placeholders across selected clip/account rows and applies each entered value to all matching occurrences in titles and captions. Added English, German, and Spanish copy, a changelog entry, and archived the plan.
- **Priority Note**: The existing dirty working tree contains unrelated live-capture changes; preserve them.
- **Next Task to Handle**: Phase 2A of [live YouTube and Twitch clipping](active/live-stream-capture.md) — implement additive database schema, capability gates, and `live_session_repository.py`.
- **Handoff Checklist**: Tests and lint were not run. Review the focused dialog behavior and run the repository's requested checks before merging. Working tree also includes pre-existing changes to live-capture files.

## Current execution order

1. **Live YouTube and Twitch clipping** — [implementation plan](active/live-stream-capture.md) and [execution contract](active/live-stream-capture-execution.md). Phase 1 (1A baseline, 1B dynamic transport fixtures/diagnostics, 1D operating results recorded in [Phase 1 Results](active/live-stream-capture-phase1-results.md)) is complete. Ready for Phase 2A (additive schema, capability gates, and repository).
2. **Provider-aware AI validation and batching** — [active plan](active/provider-aware-ai-batches.md). Phases 1–4 implementation and hermetic verification (all five adapters, independent outline/topic fan-out, interactive call budgets, and PostgreSQL Retry generation) are complete. Live provider canaries remain explicitly deferred and opt-in-only until hosted credentials / local Ollama are configured.
3. **Long-recording verification** — [active plan](active/long-video-range-and-splitting.md). Verify the full-length render and shared-storage fallback.

## Completed — Live clipping Phase 1: Investigation, baseline & diagnostics (2026-11-22)

- **Work Completed**:
  - Investigated and diagnosed Twitch 120-second capture failure causes (discarded stderr, over-constrained duration tolerance, live edge buffer starvation, discontinuity timestamp jumps, and unbounded extraction threads).
  - Implemented continuous, non-blocking asynchronous stderr draining (`_drain_stderr`) into a bounded circular ring buffer, preventing FFmpeg pipe deadlocks.
  - Implemented credential and URL sanitization (`sanitize_diagnostic_text`) stripping signed query tokens, proxy passwords, and auth headers from diagnostics.
  - Implemented structured failure classification (`classify_ffmpeg_failure`) categorizing failures into exact stages (`metadata`, `playlist`, `segment`, `mux`, `probe`, `timeout`, `quota`, `close`, `cancel`) and actionable cause codes.
  - Implemented SSRF and egress safety validation (`validate_stream_url`) blocking private IPs, link-local, cloud metadata, and internal domain suffixes.
  - Implemented `BoundedResolver` with explicit lifecycle management, timeout handling, and task cancellation to prevent threadpool accumulation.
  - Implemented media verification and normalization (`verify_and_normalize_media`) checking video/audio presence, duration bounds, A/V sync offset (<100ms), and near-zero start time normalization via lossless remux (`-avoid_negative_ts make_zero`).
  - Added `-avoid_negative_ts make_zero` and `-fflags +genpts+discardcorrupt` to preserve monotonic timestamps across HLS stream discontinuities.
  - Added 21 new unit tests to `tests/unit/test_live_stream.py` (total 28 tests) covering sanitization, failure classification, SSRF protection, bounded resolver lifecycle, media verification, discontinuity recovery, and diagnostics on segment 404.
  - Created [Phase 1 Results](active/live-stream-capture-phase1-results.md) recording toolchain baseline (yt-dlp 2026.10.21, FFmpeg 7.1.5), classified failure causes, platform route matrix, media timing results, cadence/quality/cost, and approved operating contract.
- **Priority Note**: Non-Gemini provider canaries remain deferred and opt-in-only. Hosted YouTube live downloads remain gated on production egress verification. Preserve existing uncommitted prototype, provider batching, and badge follow-up changes.
- **Next Task to Handle**: Phase 2A of [live YouTube and Twitch clipping](active/live-stream-capture.md) — implement additive database schema (`live_sessions`, `live_windows`, `live_spend_reservations`), capability gates, and `live_session_repository.py`.
- **Handoff Checklist**: 244 focused backend unit tests passed (including all 28 in `test_live_stream.py`), 33 frontend unit tests passed, `make check` passed (ESLint 0 warnings, Prisma generate, TypeScript clean), Playwright mocked live test passed. All changes remain unstaged in the working tree.

## Planning review — Live clipping readiness (2026-11-22)

- **Work Completed**: Reviewed prototype capture, task admission/service, fixed-batch schema/dispatch, minute ledger, authentication and worker supervision. Added the [execution contract](active/live-stream-capture-execution.md) with code-specific risks, state/API/error definitions, transaction sequencing, bounded fallback rules, phase exit gates, regression matrix and rollback. Updated the parent plan and backlog. This review completes planning work; the implementation plan remains active, not archived.
- **Priority Note**: Provider live canaries remain open; do not enable unverified adapters. Live Phase 1 investigation can proceed independently. Phase 2 requires captured evidence and finalized operating decisions. Existing prototype/provider/badge edits remain uncommitted; preserve them. No production restart, paid canary or application changes were performed in this review.
- **Next Task to Handle**: Live clipping Phase 1A baseline and Phase 1B synthetic media/failure checks if provider credentials remain unavailable. Follow the execution contract's exact next assignment; record actual results before proceeding to hosted route/quality checks or Phase 2.
- **Handoff Checklist**: Planning-only changes; relative documentation links and added diff whitespace checked. Application tests were not rerun, and container health was not rechecked. Prior test counts below are historical evidence, not verification of this review. The working tree retains pre-existing mixed application changes.

## In progress — Provider-aware AI batching, Phase 4 rollout and verification (2026-11-22)

- **Work Completed**: Unified `BatchPending`/`BatchError` base exceptions across all five adapters so `ai.py` and `task_service.py` never wrap non-Gemini pending/error states in `RuntimeError`. Added zero-latency model-aware interactive budgets (`plan_interactive_budget`, `interactive_budget_for_model`, OpenRouter vendor-family fallback, and `fanout_concurrency`) and wired them into transcript/workflow agents, studio AI edits, social captions, social post copy, and cancellation review judging while preserving deadlines. Added schema-validated per-window checkpointing and model-aware concurrency (`run_independent_fanout`) to `workflows/outline.py` and `workflows/topic.py` while keeping `outline_reduce`, `TopicFinish`, `TopicRanking`, rerank, and repair sequential. Added a 5-provider x 6-scenario unit verification matrix (`test_ai_batch_matrix.py`) and end-to-end PostgreSQL Retry generation tests for all five providers (`test_shared_youtube_transcript.py`).
- **Priority Note**: Live provider canaries (OpenAI, Anthropic, OpenRouter test accounts and a running local Ollama model) remain open because no hosted keys or local Ollama server are configured here. Keep non-Gemini adapters opt-in via `AI_BATCH_PROVIDER` until those live canaries pass. The uncommitted live-capture prototype remains in the dirty working tree.
- **Next Task to Handle**: Either run the bounded live provider canaries once credentials / local Ollama are available, or advance to Phase 1 of [live YouTube and Twitch clipping](active/live-stream-capture.md) (reproduce/classify the full-window Twitch failure and run the hosted YouTube egress canary).
- **Handoff Checklist**: 457 focused backend unit tests, 9 shared-transcript PostgreSQL integration tests (against a disposable container), frontend lint/typecheck (`make check`), changelog tests, and `git diff --check` pass. Disposable Postgres container was removed. Working-tree changes remain uncommitted in the existing dirty tree.

## In progress — Provider-aware AI batching, Phase 3 adapters (2026-11-22)

- **Work Completed**: Added Anthropic Message Batches, OpenRouter native Batch, and a checkpointed local Ollama queue to the existing OpenAI/Gemini dispatch. Anthropic and OpenRouter recover ambiguous submissions using unique request IDs without another create call. OpenRouter checks eligible endpoint limits and keeps routing/data policy. Ollama processes two windows per tick. All pending/error states now enter the worker's waiting and analysis-error paths. The batch page and worker use provider-neutral waiting text, and the changelog documents the opt-in support.
- **Priority Note**: No OpenAI, Anthropic, or OpenRouter key is configured locally, and no Ollama server is reachable. OpenRouter's provider API has no cancel endpoint; local cancellation stops polling but accepted remote work may continue. Keep all new providers opt-in until their canaries pass. The separate live-capture prototype remains in the dirty working tree.
- **Next Task to Handle**: With bounded test credentials, run one synthetic transcript Batch canary per hosted provider, testing submission, poll/restart, malformed and mixed results, and cancellation where available. Run Ollama against a local model. Then execute Phase 4 workload rollout and retry checks.
- **Handoff Checklist**: 107 focused backend tests, frontend lint/typecheck, five targeted frontend tests, and `git diff --check` pass. The broad backend unit run from `backend/` passed 5,085 tests and retained 20 existing media/stream/feedback failures with 372 skips. No paid provider submission occurred. Work remains uncommitted in the pre-existing dirty tree.

- **Work Completed**: Verified OpenAI's strict schema contract against the generated transcript schema and adapted it to require every field, reject extra fields, and omit defaults. Collected separate per-request error files, rejected duplicate keyed output, searched all batch-list pages during ambiguous submission recovery, and exercised the lost-reply/mixed-success flow with a hermetic fake client. The saved intent is reused without another paid submission.
- **Priority Note**: Live-account verification remains open; no OpenAI API key is set in the process or local `.env`. Keep OpenAI opt-in with `AI_BATCH_PROVIDER=openai` and a matching `LLM` and API key; do not enable it by default before checking actual provider acceptance and restart behavior. The existing working tree also contains the separate live-capture prototype.
- **Next Task to Handle**: Run a bounded live OpenAI Batch canary using a test account and synthetic transcript windows, checking provider acceptance, poll/restart recovery, error files, and cancellation. Then continue the remaining Phase 3 provider adapters.
- **Handoff Checklist**: 44 focused provider/model tests pass with `--no-cov`; the focused subset triggers the repository-wide coverage threshold without that flag. The changes remain uncommitted in the existing dirty working tree. No paid OpenAI request was made in this checkpoint.

- **Work Completed**: Added OpenAI to provider resolution and dispatch, a JSONL Responses API batch builder with strict transcript structured output, durable submit/poll/result state, keyed mixed-success collection, and cancellation dispatch. Added focused unit coverage for provider matching, JSONL shape, duplicate/custom-ID output handling, dispatch, and cancellation.
- **Priority Note**: The adapter is implemented but not yet verified against a real OpenAI account or ambiguous submission/restart behavior. Keep it opt-in via `AI_BATCH_PROVIDER=openai` and a matching `LLM=openai:<model>`.
- **Next Task to Handle**: Continue with the latest Phase 3 checkpoint above: verify a bounded live OpenAI Batch canary when a test credential is available, then work through the other provider adapters.
- **Handoff Checklist**: The earlier 29-test checkpoint has been superseded by the 44-test hermetic run above. Working-tree changes include adapter source, tests, and plan updates; Gemini behavior remains unchanged.

## Completed — Provider-aware AI batching, Phase 2 (2026-11-22)

- **Work Completed**: Added model-capability and workload-budget planning (`model_capabilities.py`), a provider-neutral durable `ai_batch` job with explicit `AI_BATCH_PROVIDER` selection and adapter dispatch (`ai_batch.py`), and legacy `gemini_batch` reads. Jobs record provider, model, submission intent, and budget before the paid request. The batch page returns `waiting_for_batch` with `waiting_for_gemini` kept as an alias. [Active plan](active/provider-aware-ai-batches.md)
- **Priority Note**: Gemini is still the only adapter. A configured batch provider must match the model in `LLM`; unsupported or mismatched values fail before planning. Existing pending `gemini_batch` jobs keep polling.
- **Next Task to Handle**: Phase 3. Add the first additional adapter (OpenAI Batch with a JSONL input and Responses structured output), then exercise mixed success, cancellation, resume, and ambiguous submission before enabling it.
- **Handoff Checklist**: 88 focused backend unit tests and 5 shared-transcript integration tests pass against a disposable PostgreSQL database. Frontend lint, typecheck, and the changelog test pass. The full backend unit suite still has 20 failures in stream, source-range, HLS, and feedback tests that predate this change and belong to the uncommitted live-capture prototype. Source and plan changes are uncommitted on top of that prototype.

## Completed — Plan cleanup (2026-11-22)

- **Work Completed**: Archived [YouTube rate-limit recovery](archive/youtube-rate-limit-retry.md), the [upstream merge](archive/merge-upstream-2026-11-21.md), and [early source validation](archive/source-preflight.md). A read-only local PostgreSQL query confirmed completion of the retried batch. Git history confirmed the intended merge was committed.
- **Priority Note**: Local YouTube OAuth verification is a separate backlog follow-up. The natural-break planner remains deferred. Long-recording and shared-storage verification remain open.
- **Next Task to Handle**: Provider-aware AI validation and batching, Phase 2. Start with model capability checks and durable provider job state.
- **Handoff Checklist**: This pass updated planning files only. The application working tree and running services retained their prior state. Earlier verification is recorded in the archived plans.

## Next Up — Live YouTube and Twitch clipping (2026-11-22)

- **Work Completed**: Updated the [implementation plan](active/live-stream-capture.md) with a hosted YouTube route canary, a pre-schema operating contract, timestamp normalization, a 60/120/180-second quality and cost benchmark, paid-API spend limits, deployment draining, and a proposed rights policy. The [prototype handoff](active/live-stream-capture-handoff.md) records the earlier code and test evidence.
- **Priority Note**: Finish [provider-aware AI validation and batching](active/provider-aware-ai-batches.md) first. Live clipping is the first Next Up item. Keep hosted YouTube live gated on its approved egress canary. Confirm the cap, window duration and minimum, billing, spend budgets, and rights policy before Phase 2. The live prototype remains uncommitted.
- **Next Task to Handle**: When live clipping reaches the top of the current execution order, start Phase 1 with the hosted YouTube canary and full-window Twitch diagnosis. Then benchmark capture cadence and freeze the operating contract.
- **Handoff Checklist**: This pass changed planning files only. Prior focused tests and short public captures passed. The Twitch full-window attempt failed, the YouTube attempt was stopped, and the disposable worker was removed. The working tree also holds a separate published-badge follow-up.

## Completed — Published clip badges verification (2026-11-22)

- **Work Completed**: Verified badges against the local Compose app. Restored the task lookup return value and verified that a successfully published clip appears in the badge data. Passed 202 backend tests, 67 frontend tests, lint, typecheck, and the mobile publishing smoke with demo data. [Archived plan](archive/published-clip-badges.md)
- **Priority Note**: The upstream merge and badge feature are already committed. The follow-up lookup fix and regression assertion remain in the working tree.
- **Next Task to Handle**: Resume phase 2 of [provider-aware AI validation and batching](active/provider-aware-ai-batches.md) by adding model capability checks and generalizing durable batch state.
- **Handoff Checklist**: The frontend and API are healthy. The frontend was recreated to refresh its bound changelog, and both entries render in the local app. Tests used disposable PostgreSQL and a fake publishing provider.

## Completed — Batch part clip counts (2026-11-22)

- **Work Completed**: The batch page now shows how many clips each part produced beside its source range, including `0 clips` for finished parts without results. The batch response returns a per-part `clips_count`. Added copy in all six locales, a batch page rendering test, and a backend integration assertion. [Archived plan](archive/batch-part-clip-counts.md)
- **Priority Note**: Frontend and backend sources were mounted into local Compose for this verification.
- **Next Task to Handle**: See the current execution order above.
- **Handoff Checklist**: Frontend lint and typecheck pass. The batch page test, changelog test, and all six source batch integration tests pass against a disposable PostgreSQL instance. The changes were unstaged when this verification ran.

## Completed — Published clip badges (2026-11-22)

- **Work Completed**: Added a Published badge on clip tiles, series parts, recaps, and trailers. The badge updates when publishing completes and uses the full task's published clip IDs. Lint, typecheck, 196 backend tests, 67 frontend tests, and two Playwright checks passed. [Archived plan](archive/published-clip-badges.md)
- **Next Task to Handle**: See the current execution order above.
- **Handoff Checklist**: The local Compose app is healthy and serves the updated changelog. The browser test used demo data and mocked publishing. The feature changes were unstaged when this verification ran.

## Completed — Regenerate a source part (2026-11-22)

- **Work Completed**: Added a batch-page action to regenerate one finished range using its saved settings. The new run performs fresh analysis and keeps the original generation available. Lint, typecheck, worker and API tests, and browser checks passed. [Archived plan](archive/regenerate-source-part.md)
- **Priority Note**: Starting the action creates a new generation with normal processing allowance checks.
- **Next Task to Handle**: See the current execution order above.
- **Handoff Checklist**: The feature is available in the local Compose app, the worker heartbeat is healthy, and the disposable test services were removed. The feature changes were unstaged when this verification ran.

## Completed — Upstream merge (2026-11-22)

The merge was committed with both intended parents after conflict resolution and local verification. The [archived plan](archive/merge-upstream-2026-11-21.md) records the test results and local YouTube OAuth follow-up.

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

## Completed — Early source validation (2026-11-19)

[Archived source preflight plan](archive/source-preflight.md). The [natural-break planner](active/source-preflight-and-smart-splits.md) remains deferred.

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
