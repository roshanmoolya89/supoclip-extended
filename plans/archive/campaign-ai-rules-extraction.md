# Plan: Campaign AI Rules Extraction from Brief

- **Status**: Completed
- **Created**: 2026-11-15
- **Completed**: 2026-11-15
- **Target Branch**: main
- **Archived From**: `plans/active/campaign-ai-rules-extraction.md`

---

## 1. Context & Objectives
Climbers and creators working on bounty/clipping campaigns (e.g. MISFITZ, 2 Bears 1 Cave, Lacy) are given lengthy rules documents (100–500 lines) with complex constraints across platforms (e.g., specific hashtags on separate lines, required on-screen handles, bio links, prohibited topics).

Manually filling individual fields for each platform was error-prone and tedious. The goal was to provide a single raw text area where users paste campaign rules or briefs, plus an "Auto-extract with AI" button that calls an LLM to parse and structure the rules into the campaign template automatically.

---

## 2. Requirements & Scope
- [x] Backend service function to parse raw brief text using LLM into structured schema (`name`, `description`, `target_platforms`, `caption_rules`, `disallowed_topics`, `hashtags`, `creator_handles`, `call_to_action`, etc.).
- [x] Dedicated authenticated API endpoint `POST /campaigns/extract-rules`.
- [x] Frontend Campaign creation/edit dialog updated with a raw brief text area and an "Auto-extract with AI" button.
- [x] Extracted fields automatically populate form inputs while allowing manual editing before saving.
- [x] Frontend Next.js API proxy route `POST /api/campaigns/[...path]` support.
- [x] Unit tests for service and API route.

---

## 3. Architecture & Technical Design
- **Backend Service**: `backend/src/services/campaign_service.py` -> `extract_campaign_rules_from_brief(brief_text: str) -> Dict[str, Any]` using LLM JSON mode with fallback validation.
- **Backend Route**: `backend/src/api/routes/campaigns.py` -> `POST /campaigns/extract-rules` accepting `{"brief_text": str}`.
- **Frontend Dialog**: `frontend/src/components/campaigns/campaign-dialog.tsx` -> added Brief input textarea with loading spinner and AI extraction trigger.
- **Frontend Proxy**: `frontend/src/app/api/campaigns/[...path]/route.ts` forwards `POST` to backend with signed session headers.

---

## 4. Verification & Testing
- [x] Backend unit tests in `backend/tests/test_campaign_service.py` and `test_campaigns_api.py`.
- [x] Frontend type check (`cd frontend && pnpm run lint`).
- [x] Live container verification: resolved uvicorn reload requirement and verified endpoint returns 400 for empty payload and extracts rules on valid brief payload.
