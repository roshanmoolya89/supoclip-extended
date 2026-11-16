# Plan: Unified Campaign Rules & Generalized Composer Settings

- **Status**: Completed
- **Created**: 2026-11-16
- **Completed**: 2026-11-16
- **Owner**: Antigravity
- **Target Branch**: main

## 1. Context & Objectives
Currently, the codebase contains two conflicting concepts of "campaign":
1. A hardcoded `campaign_style: "misfitz"` preset in `home-app.tsx` and `tasks.py` that overrides framing (`vertical_fit`), subtitle template (`misfitz_campaign`), clipping length (`campaign`), creator overlay branding, and instructions.
2. A database-backed `Campaign` model that only supports social copywriting rules (hashtags, captions, mentions, tone).

In the Composer UI, this leads to duplicate/confusing sections (`campaign-style`, `campaign-rules`, `captions`, `framing`), while video clipping instructions are hidden behind a small chip or inaccessible.

The objective is to unify all campaign rules (video layout, burned-in subtitle styles, clipping instructions, and social post copy) into the generalized `Campaign` model, streamline the Composer settings, and make video instructions clear and accessible.

---

## 2. Requirements & Scope
- **Unified Campaign Rules**: Expand `Campaign.rules` to include:
  - `video_rules`: `output_format` (framing), `clip_length`, `instructions`, and optional `creator_overlay`.
  - `subtitle_rules`: `caption_template`, `font_family`, `font_size`, `font_color`.
  - `social_rules`: existing hashtag, mention, tone, and copywriting rules.
- **Backend Task Processing Integration**:
  - When `campaign_id` is supplied to `POST /tasks`, apply the campaign's video framing, subtitle styling, and clipping instructions as defaults (merging with any user-provided instructions).
  - Maintain backward compatibility for `campaign_style: "misfitz"` by translating it to the unified rule structure.
- **Campaign Settings UI (`/settings/campaigns`)**:
  - Add video layout (framing), subtitle style, and clipping instructions to the campaign editor form.
- **Composer Settings & Input UI (`home-app.tsx`)**:
  - Replace duplicate `campaign-style` and `campaign-rules` tabs with a single, clear Campaign selector.
  - When a campaign is chosen, apply its default framing and subtitle styling.
  - Provide a clear, accessible instructions input for video links, displaying campaign instruction context when active.
  - Clarify the "Subtitles" (burned-in video text) tab.
- **Verification & Testing**:
  - Backend validation tests for the expanded rules schema.
  - Frontend TypeScript tests for campaign draft/payload conversions.
  - Changelog update with verification.

---

## 3. Architecture & Technical Design

### Data Schema (`Campaign.rules`)
```json
{
  "video_rules": {
    "output_format": "vertical_fit",
    "clip_length": "campaign",
    "instructions": "Select the strongest funny, self-contained moments...",
    "creator_overlay": "misfitz"
  },
  "subtitle_rules": {
    "caption_template": "misfitz_campaign",
    "font_family": null,
    "font_size": null,
    "font_color": null
  },
  "hashtag_rules": { "required": ["ad"], "optional": [] },
  "caption_structure": "...",
  "title_rules": "...",
  "tone": "..."
}
```

### Task Creation Flow
```mermaid
flowchart TD
    UserReq["POST /tasks with URL + optional campaign_id + optional instructions"] --> Resolve["Resolve Campaign via _resolve_task_campaign"]
    Resolve --> ApplyRules{"Campaign has rules?"}
    ApplyRules -- Yes --> MergeRules["Merge Campaign Rules:
    - Instructions = Campaign Prompt + User Prompt
    - Output Format = Task param or Campaign default
    - Caption Template = Task param or Campaign default
    - Clip Length = Task param or Campaign default"]
    ApplyRules -- No --> StandardTask["Standard Task Defaults"]
    MergeRules --> CreateTask["Create Task & Queue Worker"]
    StandardTask --> CreateTask
```

---

## 4. Implementation Phases

### Phase 1: Backend Data Model & Validation
- [x] Expand `_validate_rules` in `backend/src/services/campaign_service.py` to validate `video_rules` and `subtitle_rules`.
- [x] Update AI extraction schema in `ExtractedCampaignRules` to support video layout and clipping instructions if present in briefs.
- [x] Add unit tests in `backend/tests/unit/test_campaign_validation.py`.

### Phase 2: Backend Task Processing Integration
- [x] Update `_create_task` in `backend/src/api/routes/tasks.py` to inherit `output_format`, `caption_template`, `font_options`, `clip_length`, and clipping instructions from the resolved `campaign_id`.
- [x] Preserve backward compatibility for `campaign_style == "misfitz"`.
- [x] Pass `creator_overlay` through to media rendering when specified by campaign rules.

### Phase 3: Frontend Campaign Management (`/settings/campaigns`)
- [x] Update `frontend/src/lib/campaigns.ts` with `VideoRules` and `SubtitleRules` types, payload mapping, and formatting.
- [x] Update `frontend/src/app/settings/campaigns/page.tsx` with layout, framing, and subtitle styling fields.
- [x] Update unit tests in `frontend/src/lib/campaigns.test.ts`.

### Phase 4: Composer UI & Video Input Consolidation
- [x] Consolidate `home-app.tsx` settings: remove `campaign-style` tab, promote `campaign-rules` to a unified Campaign selector.
- [x] Ensure instructions input is easily accessible and shows active campaign instruction context.
- [x] Synchronize selected campaign with framing, subtitle template, and length presets.

### Phase 5: Verification & Changelog
- [x] Run backend unit tests and frontend Vitest suite.
- [x] Add entry to `CHANGELOG.md` and verify with `pnpm exec vitest run src/lib/changelog.test.ts`.

---

## 5. Verification & Testing
- Unit tests: `backend/tests/unit/test_campaign_validation.py`
- Frontend tests: `cd frontend && pnpm exec vitest run src/lib/campaigns.test.ts`
- Changelog test: `cd frontend && pnpm exec vitest run src/lib/changelog.test.ts`
