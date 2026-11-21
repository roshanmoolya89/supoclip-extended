# Plan: Advanced Campaign Analytics

- **Status**: Completed
- **Created**: 2026-11-17
- **Completed**: 2026-11-17
- **Owner**: Antigravity
- **Target Branch**: main

## 1. Context & Objectives
Creators and marketing teams run campaigns across multiple social platforms (YouTube, TikTok, Instagram, X, LinkedIn, etc.) using SupoClip's campaign rules and AI clipping. Currently, audience performance analytics (views, likes, comments, shares, engagement rate, virality scores) are aggregated only at the global user level (`by_provider`, `by_hook_type`, `by_duration`). There is no campaign-level aggregation to evaluate which campaigns drive the highest engagement, which platforms perform best for a specific campaign, or how predicted virality correlates with actual audience reception per campaign.

This plan builds **Advanced Campaign Analytics**:
1. Aggregating virality performance and engagement statistics across connected platforms grouped by campaign.
2. Supporting campaign-specific filtering and breakdowns on the main Analytics dashboard (`/analytics`).
3. Displaying performance badges and metric summaries on campaign management cards (`/settings/campaigns`).
4. Supplying timeseries view velocity filtered by campaign.

---

## 2. Requirements & Scope

### Core Requirements
- **Campaign Analytics Aggregation**:
  - Group `social_posts` by `campaign_id` (including null/unassigned posts).
  - Calculate:
    - Total published clips.
    - Total & average views, median views.
    - Total likes, comments, shares.
    - Average engagement rate: `(likes + comments + shares) / views`.
    - Average predicted virality score (`virality_score`).
  - Calculate platform breakdown (`by_platform`) per campaign.
  - Calculate top performing clips per campaign.
- **API Endpoints**:
  - `GET /campaigns/{campaign_id}/analytics`: Detailed analytics for a specific campaign.
  - `GET /campaigns/analytics`: Overview list of all campaigns with engagement aggregates.
  - `GET /social/performance?campaign_id={id}`: Filter general performance summary by campaign.
  - `GET /social/performance/timeseries?days={n}&campaign_id={id}`: Daily view growth filtered by campaign.
- **Frontend Integration**:
  - `/analytics`:
    - Add Campaign Filter selector (switch between All Campaigns and individual campaigns).
    - Add "By Campaign" performance table with campaign name, published clips, views, engagement rate, and virality score.
    - Dynamic chart updates when a campaign is selected.
  - `/settings/campaigns`:
    - Display performance metrics summary on each campaign card (e.g., Views, Engagement Rate, Published Posts).
    - Provide a direct link to `/analytics?campaign={id}`.
  - Full i18n support across all 6 locales (`en`, `de`, `es`, `id`, `pt`, `zh`).

### Non-Goals
- Real-time websocket streaming of social post metrics (metrics are polled asynchronously by background cron worker).
- Multi-account campaign scheduling conflicts (tracked in future backlog item).

---

## 3. Architecture & Technical Design

### Data Flow & Queries
1. `social_posts` table contains:
   - `campaign_id VARCHAR(36) REFERENCES campaigns(id)`
   - `provider VARCHAR(20)`
   - `status VARCHAR(20)`
   - `virality_score INTEGER`
   - `clip_duration DOUBLE PRECISION`
   - `published_at TIMESTAMP WITH TIME ZONE`
   - `metrics JSONB` (`views`, `likes`, `comments`, `shares`, `saves`)
2. `social_post_metrics` contains historical snapshots `(post_id, captured_at, views, likes, comments, shares)`.
3. In `backend/src/repositories/campaign_repository.py` and `social_repository.py`:
   - Add SQL queries joining `social_posts` with `campaigns` to aggregate campaign metrics.
   - Filter `daily_new_views` and `get_top_posts` by optional `campaign_id`.
4. In `backend/src/services/campaign_service.py` and `social_service.py`:
   - Service methods to return campaign performance summary, campaign timeseries, and campaign list analytics.
5. In `frontend/src/app/analytics/page.tsx`:
   - Add state for selected campaign.
   - Query `/api/social/performance` and `/api/social/performance/timeseries` with optional `campaign_id`.
   - Render Campaign Breakdown section.

---

## 4. Implementation Steps

### Phase 1: Backend Repository & Service Queries
- [ ] Implement `get_campaign_performance_summary` in `social_repository.py` / `campaign_repository.py`.
- [ ] Implement `get_all_campaigns_performance` in `campaign_repository.py`.
- [ ] Add `campaign_id` parameter to `get_daily_new_views` in `social_repository.py`.
- [ ] Add `campaign_id` parameter to `get_top_posts` in `social_repository.py`.
- [ ] Add `campaign_id` parameter to `get_performance_summary` in `social_service.py`.
- [ ] Implement `get_campaign_analytics` in `campaign_service.py`.

### Phase 2: API Endpoints
- [ ] Expose `GET /campaigns/analytics` in `backend/src/api/routes/campaigns.py`.
- [ ] Expose `GET /campaigns/{campaign_id}/analytics` in `backend/src/api/routes/campaigns.py`.
- [ ] Add `campaign_id` query param to `GET /social/performance` in `backend/src/api/routes/social.py`.
- [ ] Add `campaign_id` query param to `GET /social/performance/timeseries` in `backend/src/api/routes/social.py`.

### Phase 3: Frontend Types & Analytics Dashboard
- [ ] Update `frontend/src/lib/campaigns.ts` and `frontend/src/lib/social.ts` with campaign performance types.
- [ ] Update `frontend/src/app/analytics/page.tsx`:
  - Campaign selector toggle / dropdown.
  - "By Campaign" analytics table.
  - Pass `campaign_id` to performance and timeseries fetch requests.
- [ ] Update `frontend/src/app/settings/campaigns/page.tsx`:
  - Show campaign performance badge / metrics on campaign cards.
  - Direct link to filtered analytics.

### Phase 4: i18n & Translations
- [ ] Add translation strings to `frontend/messages/*/analytics.json` and `frontend/messages/*/campaigns.json` across all 6 locales (`en`, `de`, `es`, `id`, `pt`, `zh`).

### Phase 5: Verification & Testing
- [ ] Unit tests for repository queries and service methods in `backend/tests/unit/test_campaign_repository.py` and `test_social_service.py`.
- [ ] Integration tests for API routes in `backend/tests/integration/test_campaign_analytics.py`.
- [ ] Frontend typecheck and lint (`make check`).
- [ ] Frontend vitest tests for `messages.test.ts` and `changelog.test.ts`.
- [ ] Update root `CHANGELOG.md`.

---

## 5. Verification & Testing
- [ ] Backend test suite: `pytest tests/unit/test_campaign_service.py tests/unit/test_social_service.py`
- [ ] Integration test: `pytest tests/integration/test_campaign_analytics.py`
- [ ] Frontend checks: `pnpm run lint` and `pnpm run typecheck`
- [ ] Localization checks: `vitest run src/i18n/messages.test.ts`
- [ ] Changelog check: `vitest run src/lib/changelog.test.ts`

---

## 6. Changelog & Documentation
- [ ] User-facing changes documented under `## 2026-11-17` in `CHANGELOG.md`.
- [ ] Archive plan to `plans/archive/advanced-campaign-analytics.md` upon completion.
