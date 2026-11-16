# Plan: Campaign Platform Expansion

- **Status**: Completed
- **Created**: 2026-11-16
- **Completed**: 2026-11-16
- **Owner**: Agent
- **Target Branch**: main

## 1. Context & Objectives
Previously, campaigns restricted target platforms and platform overrides strictly to `SUPPORTED_PROVIDERS` (`("youtube", "tiktok", "instagram")`).
However, creators run marketing campaigns across numerous social channels and formats, including X (Twitter), LinkedIn, Facebook, Threads, and custom publishing destinations. When extracting briefs or configuring campaigns, attempts to add platforms like `x`, `linkedin`, or custom destinations resulted in validation errors (`Unknown platform 'x'`).

The objective was to expand campaign platform support so that:
1. Campaigns support core video platforms (`youtube`, `instagram`, `tiktok`) as well as expanded platforms (`x`, `linkedin`, `facebook`, `threads`) and arbitrary custom platform identifiers.
2. Platform-specific specs (caption limits, title support, hashtag rules, and mention formatting) are defined for expanded platforms in `backend/src/services/social_content/platforms.py`.
3. Brief extraction (`extract_rules_from_brief`) extracts and preserves rules and platform overrides for X, LinkedIn, Threads, and other detected platforms.
4. The campaign settings UI in `frontend/src/app/settings/campaigns/page.tsx` and composer allow selecting and configuring rules/overrides for expanded and custom platforms with appropriate icons, labels, and validation.

---

## 2. Requirements & Scope
- [x] **Backend Platform Registry & Validation**:
  - Defined `BUILTIN_CAMPAIGN_PLATFORMS` containing built-in platforms (`youtube`, `instagram`, `tiktok`, `x`, `linkedin`, `facebook`, `threads`).
  - Allowed campaign `platforms` and `platform_overrides` to accept built-in campaign platforms as well as valid custom alphanumeric slugs (1..20 chars, `^[a-z0-9_-]+$`) to fit `clip_social_content.provider VARCHAR(20)`.
  - Updated `backend/src/services/social_content/platforms.py` with dedicated specs for `x` (280 char limit), `linkedin` (3000 chars), `threads` (500 chars), `facebook` (63k chars), and a flexible generic fallback for custom platforms.
  - Updated `ExtractedCampaignRules` prompt and extraction parser in `campaign_service.py` to recognize expanded and custom platforms from briefs.
- [x] **Social Content Generation for Expanded Platforms**:
  - `SocialContentGenerationService` can generate single and batch post copy for all campaign platforms (YouTube, Instagram, TikTok, X, LinkedIn, Threads, and custom platforms).
  - Correctly fit post copy according to each platform's character limits and title rules (e.g. X caption 280, YouTube title 100).
- [x] **Frontend Platform Expansion**:
  - Updated `CAMPAIGN_PLATFORMS` in `frontend/src/lib/campaigns.ts` with expanded platforms and support for custom platform identifiers.
  - Added labels and platform icons for X, LinkedIn, Threads, Facebook, and custom in `frontend/src/components/social-provider-icon.tsx`.
  - Updated campaign settings page (`frontend/src/app/settings/campaigns/page.tsx`) to let users toggle expanded platforms and add custom platform overrides.
- [x] **Translations & Documentation**:
  - Added platform labels and localized helper texts in `messages/*/campaigns.json` across en, de, es, id, pt, zh.
  - Added changelog entry in `CHANGELOG.md` and verified with `changelog.test.ts`.

---

## 3. Architecture & Technical Design

### Backend Platform Specifications (`backend/src/services/social_content/platforms.py`)
- `X` / `TWITTER`: caption_max: 280, title_max: None, hashtag_max: 5, handle_re: `^[A-Za-z0-9_]{1,15}$`.
- `LINKEDIN`: caption_max: 3000, title_max: None, hashtag_max: 5, handle_re: `^[A-Za-z0-9\-]{3,100}$`.
- `THREADS`: caption_max: 500, title_max: None, hashtag_max: 10, handle_re: `^[A-Za-z0-9._]{1,30}$`.
- `FACEBOOK`: caption_max: 63206, title_max: 255, hashtag_max: 30.
- Custom platforms: fallback to generic spec (4000 char cap).

### Campaign Service Validation (`backend/src/services/campaign_service.py`)
- Distinguishes between `SUPPORTED_PROVIDERS` (OAuth publishing: YouTube, TikTok, Instagram) and `BUILTIN_CAMPAIGN_PLATFORMS` (copywriting & campaign rules).
- Allows alphanumeric slugs for custom platform names up to 20 characters matching database column constraints.

---

## 4. Implementation Steps
- [x] Step 1: Update `backend/src/services/social_content/platforms.py` with expanded platform specs (`x`, `linkedin`, `threads`, `facebook`).
- [x] Step 2: Update `backend/src/services/campaign_service.py` validation and brief extraction for expanded platforms.
- [x] Step 3: Backend tests in `backend/tests/unit/test_campaign_validation.py` and `backend/tests/unit/test_social_content_generation.py`.
- [x] Step 4: Frontend library updates in `frontend/src/lib/campaigns.ts` and `frontend/src/components/social-provider-icon.tsx`.
- [x] Step 5: Frontend UI updates in `frontend/src/app/settings/campaigns/page.tsx` for expanded platform toggles and overrides.
- [x] Step 6: Translations across `frontend/messages/*/campaigns.json` and verification (`vitest`, `tsc`, `eslint`).

---

## 5. Verification & Testing
- [x] Backend test: validated creation and updates of campaigns with `x`, `linkedin`, `threads`, and custom platforms.
- [x] Backend test: verified brief extraction parses X, LinkedIn, and Threads rules from raw brief text.
- [x] Backend test: verified `SocialContentGenerationService` fits content according to platform specs (e.g. 280 char limit for X).
- [x] Frontend test: vitest checks for campaign platform rendering, platform overrides, and custom platform additions.
- [x] Type & lint check: `tsc --noEmit` and `eslint` clean.
