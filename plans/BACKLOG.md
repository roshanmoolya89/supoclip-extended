# Task Backlog & Execution Queue

This backlog maintains task priority and ordering for SupoClip. Work items move sequentially from **Next Up** to **In Progress**, and upon completion move to **Completed Tasks** with their plan archived.

---

## Priority Order

### 1. In Progress
*(None currently active)*

---

## Priority Order

### 1. Next Up (High Priority)
1. **Advanced Campaign Analytics**:
   - Aggregate virality performance and engagement statistics across connected platforms grouped by campaign.

---

### 2. Backlog (Future & Planned)
- **Multi-Account Campaign Scheduling**:
   - Staggered publishing across multiple connected creator accounts with conflict prevention.

---

## Completed Tasks

| Date | Task | Plan Reference | Notes |
|---|---|---|---|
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
