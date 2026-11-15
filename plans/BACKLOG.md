# Task Backlog & Execution Queue

This backlog maintains task priority and ordering for SupoClip. Work items move sequentially from **Next Up** to **In Progress**, and upon completion move to **Completed Tasks** with their plan archived.

---

## Priority Order

### 1. In Progress
*(Currently empty - ready for next task assignment)*

---

### 2. Next Up (High Priority)
1. **[E2E Verification & Polish] Full Campaign Workflow E2E Smoke Test**:
   - Verify complete end-to-end user path: Create campaign via AI brief extraction -> Generate clips -> Generate social caption packages respecting campaign rules -> Verify UI preview and export.
   - Run `cd frontend && pnpm run test:polish`.
2. **[Backend Container Auto-Reload] Enable Dev Auto-Reload for Backend in Compose**:
   - Add `--reload` flag or development override in `docker-compose.yml` for `backend` service so FastAPI route changes hot-reload without needing manual container restarts.

---

### 3. Backlog (Future & Planned)
- **Token Usage & Quota Monitoring Dashboard**:
   - Provide a UI indicator of token expenditure during clip and caption batch generation.
- **Campaign Platform Expansion**:
   - Support additional custom platforms or formats beyond TikTok, Reels, Shorts, and X in campaign templates.
- **Batch Export for Campaign Clips**:
   - 1-click download of all rendered clips packaged with their platform-specific caption texts in a single zip archive.

---

## Completed Tasks

| Date | Task | Plan Reference | Notes |
|---|---|---|---|
| 2026-11-15 | Campaign AI Rules Extraction | [`plans/archive/campaign-ai-rules-extraction.md`](archive/campaign-ai-rules-extraction.md) | Added single textarea for briefs + AI extraction button + backend parser |
| 2026-11-15 | Batch Caption Generation (5 Clips) | [`plans/archive/batch-caption-generation.md`](archive/batch-caption-generation.md) | Batched on-demand & campaign caption generation to prevent token overruns |
| 2026-11-15 | Planning & Session Management Infrastructure | [`plans/README.md`](README.md) | Established `plans/` hierarchy, `CURRENT_SESSION.md`, `BACKLOG.md`, active & archive folders |
