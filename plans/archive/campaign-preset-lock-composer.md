# Plan: Campaign Smart Preset Lock in Composer

- **Status**: Completed
- **Created**: 2026-11-16
- **Completed**: 2026-11-16
- **Owner**: Agent
- **Target Branch**: main

## 1. Context & Objectives
Now that campaigns can define full video rules (layout/framing, clip length, AI clipping instructions) and subtitle styling (template, font, colors) alongside social copywriting rules, campaigns effectively serve as brand presets.
However, in the Composer settings (`frontend/src/components/home-app.tsx`), when a campaign is selected:
1. The Subtitles/Captions, Framing, and Clip Length controls remain active, creating ambiguity over whether manual tweaks override the campaign or are ignored.
2. The legacy hardcoded "Misfitz" radio button still exists alongside user-defined campaigns.

The goal is to implement **Campaign Smart Preset Lock**:
- When a campaign is chosen, the composer treats it as a brand preset.
- Settings configured by the campaign are automatically applied and locked with a clear indicator: `Preset by [Campaign Name]` with an edit link to `Settings → Campaigns`.
- For any settings that the campaign does *not* explicitly define, sensible system defaults apply (e.g., Default subtitle template, Auto length, 9:16 Vertical crop).
- Remove the legacy hardcoded "Misfitz" radio button from the campaign selector.
- When "No campaign" (`None`) is chosen, all composer settings remain completely unlocked and manually adjustable.

---

## 2. Requirements & Scope
- [x] **Campaign Preset Detection & Application in Composer (`frontend/src/components/home-app.tsx`)**:
  - Detect which settings are provided by `selectedCampaign.rules`:
    - `video_rules.output_format`: If defined, apply and lock framing. If omitted, default to standard framing (`vertical`).
    - `video_rules.clip_length`: If defined, apply and lock length. If omitted, default to `auto`.
    - `subtitle_rules.caption_template`: If defined, apply and lock caption template. If omitted, default to `default`.
    - Subtitle styling (font family, font size, font color) from `subtitle_rules`.
  - When locked by campaign:
    - Display a badge / status in the Composer tab header: `Preset by {campaign.name}`.
    - Inside the tab, display an informative banner/notice indicating the setting is governed by the campaign, with a direct link to edit the campaign in `/settings/campaigns`.
    - Disable the radio/switch controls in that section while the campaign preset is active.
- [x] **Remove Legacy Misfitz Option**:
  - Remove the hardcoded Misfitz radio button and `isMisfitzCampaign` special-casing in `home-app.tsx`.
  - Ensure task submission payload passes `campaign_id` properly.
- [x] **Composer Settings Summary & Reset**:
  - Update composer chip summaries (e.g., `captionSummary`, `lengthSummary`, `framingSummary`) to reflect the campaign preset values.
  - Reset button resets to defaults or active campaign defaults.
- [x] **Localization & Copy**:
  - Add localized strings for preset badges and helper notices in `frontend/messages/*/composer.json` or `task.json`.
- [x] **Verification**:
  - Unit tests in `frontend/src/components/home-app.test.tsx` verifying preset lock, unconfigured fallbacks, and "None" manual unlock.
  - Verification with `tsc --noEmit`, `eslint`, and `changelog.test.ts`.

---

## 3. Architecture & Implementation Steps
1. **Step 1**: Analyze `home-app.tsx` state and remove legacy `campaignStyle === "misfitz"` logic.
2. **Step 2**: Enhance `applyCampaign` in `home-app.tsx`:
   - Inspect `campaign.rules.video_rules` and `campaign.rules.subtitle_rules`.
   - Apply preset values when present, or fall back to system defaults when absent.
   - Track locked fields: `lockedByCampaign: { length: boolean, captions: boolean, framing: boolean }`.
3. **Step 3**: Update Composer sections (`length`, `captions`, `framing`):
   - When locked, show preset notice with link to `/settings/campaigns` and disable radio options.
4. **Step 4**: Translations across locales (`en`, `de`, `es`, `id`, `pt`, `zh`).
5. **Step 5**: Update `home-app.test.tsx` and run Vitest.
6. **Step 6**: Update `CHANGELOG.md` and archive plan.
