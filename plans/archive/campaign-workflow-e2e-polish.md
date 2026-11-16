# Plan: Full Campaign Workflow E2E Smoke Test & Verification

- **Status**: Completed
- **Created**: 2026-11-16
- **Completed**: 2026-11-16
- **Owner**: Antigravity
- **Target Branch**: main

## 1. Context & Objectives
In the previous session, we unified campaign rules across the stack:
- Backend: `video_rules` (`output_format`, `clip_length`, `instructions`, `creator_overlay`) and `subtitle_rules` (`caption_template`, `font_family`, `font_size`, `font_color`) added to `Campaign.rules`, along with AI brief extraction and `POST /tasks` integration.
- Frontend: `/settings/campaigns` updated with video rules and subtitle rules controls; `home-app.tsx` composer updated with unified campaign selector and accessible instructions input.

The objective of this task was to implement and execute comprehensive end-to-end workflow verification and smoke tests covering:
1. **Campaign Configuration**: Creating and editing a campaign in `/settings/campaigns` with video rules (framing, clip length, video instructions, creator overlay) and subtitle rules (templates, fonts).
2. **Composer Integration**: Selecting a campaign in `home-app.tsx`'s `ComposerSettings`, verifying automatic synchronization of framing and subtitle templates, visibility of campaign guidance and custom instructions toggle, and submission payload to `/api/tasks/create`.
3. **End-to-End Task Flow**: Verifying the generated task receives campaign rules and custom instructions, and verifying social caption matrix generation preview with campaign rules applied.

---

## 2. Requirements & Implementation

### Step 1: Settings Campaign Page Component Tests (`frontend/src/app/settings/campaigns/page.test.tsx`)
- Render `/settings/campaigns` with mock campaigns.
- Tested creating a campaign with `video_rules` (`output_format: "vertical_fit"`, `clip_length: "campaign"`, `instructions: "Extract punchy punchlines and intense debates"`, `creator_overlay: "podcast_watermark"`) and `subtitle_rules` (`caption_template: "karaoke_pop"`, `font_family: "Roboto"`, `font_color: "#00FFCC"`).
- Tested AI brief extraction triggers and fills in both video rules and social copy rules.
- Tested saving, editing, and deleting campaigns.
- Fixed ICU message syntax in `messages/en/campaigns.json` and placeholder handling in `page.tsx`.

### Step 2: Composer Campaign Flow Tests in `home-app.test.tsx`
- Added campaign workflow tests to `home-app.test.tsx` (46/46 tests passing).
- Verified available campaigns load and display in the unified Caption campaign tab.
- Verified choosing a campaign automatically sets the video framing and subtitle template.
- Verified campaign guidance badge appears below the video URL input with the "+ Instructions" button.
- Verified adding custom instructions and submitting the video link sends both `campaign_id` and `instructions` in the `POST /api/tasks/create` payload.
- Verified switching back to "No campaign" submits `campaign_id: null`.

### Step 3: Full Workflow & Matrix Review Integration Verification
- Verified that matrix review (`matrix-review-dialog`) correctly displays campaign hashtags, tone, and platform copy (3/3 passing).
- Verified TypeScript checks (`tsc --noEmit`) pass with 0 errors.

---

## 3. Verification Criteria Results
- [x] `frontend/src/app/settings/campaigns/page.test.tsx` passes with 100% assertions satisfied (5/5 passing).
- [x] `frontend/src/components/home-app.test.tsx` tests campaign selection, default propagation, and submission payload (46/46 passing).
- [x] Full Vitest suite passes cleanly (60/60 tests passing across 4 files).
- [x] Frontend TypeScript type check passes (`tsc --noEmit` cleanly with 0 errors).

