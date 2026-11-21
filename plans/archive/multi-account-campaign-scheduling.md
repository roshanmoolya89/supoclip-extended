# Plan: Multi-Account Campaign Scheduling & Conflict Prevention

- **Status**: Completed
- **Created**: 2026-11-17
- **Completed**: 2026-11-17
- **Owner**: Antigravity
- **Target Branch**: main

## 1. Context & Objectives
Creators and social media teams often connect multiple accounts (e.g., secondary YouTube channels, brand TikTok profiles, creator partner Instagram accounts). When batch-publishing campaign clips or scheduling posts, scheduling multiple videos to the same account at the exact same timestamp or within tight intervals triggers platform flood/spam filters (e.g., YouTube Shorts limits or TikTok rate-limiting). Furthermore, scheduling new posts without checking existing queued posts in the database causes scheduling collisions.

This plan implements **Multi-Account Campaign Scheduling & Conflict Prevention**:
1. Staggered scheduling per account (or across all campaign items) to prevent account flooding.
2. Database-backed scheduling conflict detection for `social_account_id` within a configurable buffer window.
3. Automatic conflict resolution: pushing colliding posts to the next available conflict-free slot.
4. Conflict check API route (`GET /social/schedule/check-conflicts`) and options in `POST /social/posts/batch` and `POST /social/posts`.
5. Frontend matrix publisher and clip publisher updates for multi-account stagger and conflict prevention with user feedback.

---

## 2. Requirements & Scope

### Core Requirements
- **Conflict Detection in Repository**:
  - `SocialRepository.get_conflicting_scheduled_posts`: query existing posts for a `social_account_id` where `status IN ('scheduled', 'queued', 'publishing')` within `[timestamp - buffer, timestamp + buffer]`.
  - `SocialRepository.find_next_available_slot`: iteratively advance candidate timestamp past existing posts until a window of at least `min_interval_seconds` (default: 300s / 5m) is free.
- **Service Layer Multi-Account Scheduling**:
  - `SocialService.create_post`:
    - If `scheduled_for` is provided and `prevent_conflicts=True`:
      - If conflict exists and `auto_resolve_conflicts=True`, automatically assign the next available slot.
      - If `auto_resolve_conflicts=False`, raise `SocialConflictError`.
  - `SocialService.create_posts_batch`:
    - Support `stagger_mode: "per_account" | "global"`. In `"per_account"` mode, staggering offsets apply per account so multiple channels can publish their first clip at the target time, while subsequent clips on the same channel are spaced out.
    - Validate and resolve conflicts against existing database posts for each account during batch creation.
- **API Endpoints**:
  - `GET /social/schedule/check-conflicts`: check if a target datetime conflicts with existing scheduled posts on a `social_account_id`.
  - Update `POST /social/posts` and `POST /social/posts/batch` to accept `stagger_mode`, `prevent_conflicts`, and `auto_resolve_conflicts`.
- **Frontend UI**:
  - `MatrixReviewDialog`:
    - Staggering controls: Stagger per account toggle / buffer interval.
    - Conflict prevention toggle and feedback showing resolved scheduled times.
  - `ClipPublisher`:
    - When scheduling to multiple accounts, coordinate scheduling with conflict prevention.
  - Full i18n support across all 6 locales (`en`, `de`, `es`, `id`, `pt`, `zh`).

### Non-Goals
- Real-time calendar drag-and-drop view (visual calendar is planned for a dedicated future feature).
- Modifying posts that are already in `published` or `failed` status.

---

## 3. Architecture & Technical Design

### Data Flow
```mermaid
flowchart TD
    BatchReq["Batch Schedule Request\n(Clips + Accounts + Base Time + Stagger)"] --> Group["Group by social_account_id"]
    Group --> CheckDB["SocialRepository.find_next_available_slot\n(Query existing scheduled posts)"]
    CheckDB --> SlotFound["Conflict-Free Slot Allocated"]
    SlotFound --> SavePost["INSERT INTO social_posts (status='scheduled', scheduled_for=slot)"]
    SavePost --> Response["Return accepted posts with adjusted schedule times"]
```

---

## 4. Implementation Steps

### Phase 1: Repository Queries & Conflict Detection
- [x] Implement `get_conflicting_scheduled_posts` in `backend/src/repositories/social_repository.py`.
- [x] Implement `find_next_available_slot` in `backend/src/repositories/social_repository.py`.

### Phase 2: Service Layer Stagger & Conflict Resolution
- [x] Define `SocialConflictError` in `backend/src/services/social_service.py`.
- [x] Extend `SocialService.create_post` with conflict detection and auto-resolution.
- [x] Extend `SocialService.create_posts_batch` with `stagger_mode="per_account"` and account-aware collision avoidance.

### Phase 3: API Routes & Conflict Checking
- [x] Expose `GET /social/schedule/check-conflicts` in `backend/src/api/routes/social.py`.
- [x] Update `POST /social/posts/batch` and `POST /social/posts` in `backend/src/api/routes/social.py`.

### Phase 4: Frontend UI Updates & i18n
- [x] Update `frontend/src/components/app/matrix-review-dialog.tsx` with multi-account staggering and conflict avoidance controls.
- [x] Add i18n translations across all 6 locales in `social.json` and `messages.test.ts`.

### Phase 5: Verification & Testing
- [x] Unit tests for `SocialService` and `SocialRepository` multi-account conflict resolution.
- [x] Integration tests in `backend/tests/integration/test_social_scheduling_conflicts.py`.
- [x] Frontend tests (`pnpm run typecheck`, `pnpm run lint`, Vitest).
- [x] Update root `CHANGELOG.md` and archive plan.
