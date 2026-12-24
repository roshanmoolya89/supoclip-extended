# Task Backlog & Execution Queue

This backlog maintains task priority and ordering for SupoClip. Work items move sequentially from **Next Up** to **In Progress**, and upon completion move to **Completed Tasks** with their plan archived.

---

## Priority Order

Resume from the first open item under **In Progress**, then take **Next Up** in order. See the [current session](CURRENT_SESSION.md#current-execution-order) for the immediate action.

### In Progress
- **Live YouTube and Twitch capture** — [active plan](active/live-stream-capture.md) and [execution contract](active/live-stream-capture-execution.md). Phase 1 (1A baseline, 1B dynamic transport fixtures, diagnostics, and 1D operating results recorded in [Phase 1 Results](active/live-stream-capture-phase1-results.md)) is complete. Advancing to Phase 2A (additive schema, capability gates, and repository).
- **Provider-aware AI validation and batching** — [active plan](active/provider-aware-ai-batches.md). Phases 1–4 implementation and hermetic unit/PostgreSQL verification are complete for all five adapters, independent outline/topic fan-out, and interactive call budgets. Bounded live provider canaries remain explicitly deferred and opt-in-only until hosted credentials / local Ollama are configured.

### Next Up (High Priority)
- **Long-recording verification** — [long video plan](active/long-video-range-and-splitting.md). Verify a full-length render and the shared-storage fallback with a suitable test source and storage configuration.

---

### 3. Backlog (Future & Planned)
- **Local YouTube OAuth verification** — Verify sign-in once the local callback is registered. See the [archived upstream merge](archive/merge-upstream-2026-11-21.md#follow-up).
- **Natural-break planner** — [deferred proposal](active/source-preflight-and-smart-splits.md). Optional natural-break planning remains deferred. See the [archived source preflight milestone](archive/source-preflight.md) for the shipped duration check and estimates.
- **Instagram OAuth setup and live publishing validation** — [parked plan](active/instagram-oauth-setup.md). The test account was disabled. Resume when an eligible Instagram account is available.

---

## Completed Tasks

- [Protect scheduled YouTube uploads](archive/planner-privacy.md) — Completed 2026-12-18.

- [Upload Planner](archive/upload-planner.md) — Completed 2026-12-18.

- [Multi-publish captions](archive/multi-publish-copy.md) — Completed 2026-12-17.

- [Library category filter](archive/library-category-filter.md) — 2026-12-16

- [Campaign instructions](archive/campaign-instructions.md) — 2026-12-16

- [Campaign access recovery](archive/campaign-access-recovery.md) — 2026-12-16

| Date | Task | Plan Reference | Notes |
|---|---|---|---|
| 2026-11-22 | Batch placeholder replacement | [Archived plan](archive/batch-placeholder-replacement.md) | Added one replacement field per unresolved mention token in Review & Publish Clips, applying values across selected rows. Verification was not run. |
| 2026-11-22 | Live clipping Phase 1: Investigation & diagnostics | [Active plan](active/live-stream-capture.md) | Established yt-dlp/FFmpeg baseline, diagnosed Twitch failure, implemented continuous stderr drain, sanitized diagnostics, SSRF egress validation, bounded resolver, and media normalization. [Phase 1 Results](active/live-stream-capture-phase1-results.md) |
| 2026-11-22 | YouTube rate-limit recovery | [Archived plan](archive/youtube-rate-limit-retry.md) | Verified shared cooldown and deferred retries. The retried local batch reached completion with its saved highlight plan. |
| 2026-11-22 | Upstream merge | [Archived plan](archive/merge-upstream-2026-11-21.md) | Git history confirms the merge. Local YouTube OAuth verification is a separate follow-up. |
| 2026-11-22 | Batch part clip counts | [Archived plan](archive/batch-part-clip-counts.md) | The batch page shows how many clips each part produced, including zero for finished parts. |
| 2026-11-22 | Published clip badges | [Archived plan](archive/published-clip-badges.md) | Generated clip cards show Published when a connected account finishes posting the clip. |
| 2026-11-22 | Regenerate a source part | [Archived plan](archive/regenerate-source-part.md) | Starts a fresh generation for the selected range and preserves the previous clips. |
| 2026-11-21 | Source batch empty part | [Archived plan](archive/source-batch-empty-part.md) | Empty parts link to the full batch. The reported batch has ten saved highlights awaiting YouTube video access. |
| 2026-11-21 | Model-specific Gemini Batch output limits | [Archived plan](archive/gemini-batch-model-output-limits.md) | Checks the configured model before submission and reduces requested candidates when the output budget is smaller. |
| 2026-11-21 | Gemini Batch output recovery | [Archived plan](archive/gemini-batch-output-recovery.md) | Updated the request schema and output limits, recovered six windows from the completed job, and verified local retry readiness. |
| 2026-11-21 | Gemini Batch for long YouTube highlights | [Archived phases](archive/gemini-batch-highlights.md) | Enabled locally. Preserves the existing retry, saves provider jobs while waiting, and resumes rendering automatically. |
| 2026-11-21 | Shared transcript for long YouTube batches | [Archived phases](archive/shared-youtube-transcript.md) | Enabled locally after verifying durable transcription and analysis, cross-boundary clip ownership, and cancellation. |
| 2026-11-21 | Audio-first YouTube source parts | [Archived plan](archive/youtube-part-audio-first.md) | Verified audio first and selected video on a real long YouTube source, plus caption timing and reuse on retry. |
| 2026-11-21 | Direct YouTube source parts | [Archived plan](archive/direct-youtube-source-parts.md) | Local preflight offers range and split choices without a proxy. Verified direct worker downloads at hour four and at the end of a long source. |
| 2026-11-19 | Early source validation | [Archived plan](archive/source-preflight.md) | Verified duration, estimated split counts, retry feedback, and upload preflight in the composer. |
| 2026-11-18 | Campaign Opt-out Semantics | [`plans/archive/campaign-opt-out-semantics.md`](archive/campaign-opt-out-semantics.md) | Fixed handling for `campaign_id: null` in task creation, resolving explicit opt-outs to None rather than falling back to account default campaigns, removed default campaign auto-mutation in social content generation, and prevented unattached export fallback. |
| 2026-11-18 | Editor Font Expansion | [`plans/archive/editor-font-expansion.md`](archive/editor-font-expansion.md) | Added `Montserrat-Variable-wght` to `CaptionStyle.font` Literal and `FONTS`, enabling clips generated with `misfitz_campaign` to retain their fonts in editor state, render output, and canvas preview, and added Montserrat to the editor inspector dropdown. |
| 2026-11-17 | Multi-Account Campaign Scheduling & Conflict Prevention | [`plans/archive/multi-account-campaign-scheduling.md`](archive/multi-account-campaign-scheduling.md) | Staggered multi-account scheduling (per-account or global sequence), conflict detection within configurable buffer window, automatic slot collision resolution, API endpoint GET /social/schedule/check-conflicts, and frontend MatrixReviewDialog & ClipPublisher controls with complete 6-locale i18n support. |
| 2026-11-17 | Advanced Campaign Analytics | [`plans/archive/advanced-campaign-analytics.md`](archive/advanced-campaign-analytics.md) | Aggregated audience engagement, views, likes, comments, shares, engagement rates, and predicted virality scores grouped by campaign. Added campaign filter and breakdown table to Analytics dashboard, live performance metrics and deep-links on Campaign Settings cards, and endpoints `GET /campaigns/analytics`, `GET /campaigns/{id}/analytics`, and scoped `GET /social/performance`. |
| 2026-11-17 | Instagram Reels Publishing Integration | [`plans/archive/instagram-reels-publishing.md`](archive/instagram-reels-publishing.md) | Refactored Instagram provider to asynchronous container lifecycle (`pending_handle`), added pre-upload video validation with ffprobe, implemented atomic compare-and-set claim locking in social repository to prevent duplicate publishing, updated clip publisher UI to reflect account visibility, and surfaced account type badges. |
| 2026-11-17 | Post-Merge Campaign Regression Alignment | [`plans/archive/merge-campaign-regression-alignment.md`](archive/merge-campaign-regression-alignment.md) | Resolved 13 post-merge regressions: hoisted source validation, strict clip length 422s, restored hormozi THEBOLDFONT, aligned TikTok spec, creator mentions, AI worker queue isolation, and hermetic sqlite/agent tests. |
| 2026-11-16 | Generate More Clips on Demand with AI Evaluation | [`plans/archive/generate-more-clips.md`](archive/generate-more-clips.md) | Evaluates transcript against existing clips and source duration. Cuts & appends new clips if viable, or returns an AI explanation if no further clips can be generated. |
| 2026-11-16 | Campaign Smart Preset Lock in Composer | [`plans/archive/campaign-preset-lock-composer.md`](archive/campaign-preset-lock-composer.md) | Locked composer length, captions, and framing to active campaign rules with preset badges, notices, and default fallbacks; removed legacy Misfitz |
| 2026-11-16 | Batch Export for Campaign Clips | [`plans/archive/batch-export-campaign-clips.md`](archive/batch-export-campaign-clips.md) | 1-click download of all rendered clips packaged with platform copy, individual platform text files, structured metadata, and transcripts in a ZIP |
| 2026-11-16 | Campaign Platform Expansion (X, LinkedIn, Threads, Facebook, Custom) | [`plans/archive/campaign-platform-expansion.md`](archive/campaign-platform-expansion.md) | Added platform specs, validation, brief extraction, generator support, brand icons, and settings UI for expanded built-in and custom platform slugs |
| 2026-11-16 | UI Token Indicator for Clip & Caption Generation | [`plans/archive/token-usage-indicator.md`](archive/token-usage-indicator.md) | Added token expenditure indicator on task view and caption flows with detailed input/output and per-stage breakdown |
| 2026-11-16 | Backend Dev Auto-Reload in Compose | [`plans/archive/backend-dev-autoreload.md`](archive/backend-dev-autoreload.md) | Added dynamic `--reload --reload-dir /app/src` support in docker-compose.yml with `BACKEND_RELOAD` toggle |
| 2026-11-16 | Full Campaign Workflow E2E Smoke Test | [`plans/archive/campaign-workflow-e2e-polish.md`](archive/campaign-workflow-e2e-polish.md) | Verified end-to-end campaign creation, AI brief extraction, composer synchronization, and task payload submission |
| 2026-11-16 | Unified Campaign Rules & Composer | [`plans/archive/unified-campaign-rules-and-composer.md`](archive/unified-campaign-rules-and-composer.md) | Generalized campaigns to support video layout, subtitle styles, and clipping instructions; streamlined composer settings and video link instructions input |
| 2026-11-15 | Campaign AI Rules Extraction | [`plans/archive/campaign-ai-rules-extraction.md`](archive/campaign-ai-rules-extraction.md) | Added single textarea for briefs + AI extraction button + backend parser |
| 2026-11-15 | Batch Caption Generation (5 Clips) | [`plans/archive/batch-caption-generation.md`](archive/batch-caption-generation.md) | Batched on-demand & campaign caption generation to prevent token overruns |
| 2026-11-15 | Planning & Session Management Infrastructure | [`plans/README.md`](README.md) | Established `plans/` hierarchy, `CURRENT_SESSION.md`, `BACKLOG.md`, active & archive folders |
