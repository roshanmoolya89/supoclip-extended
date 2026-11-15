# Handoff: Phase 4 & Phase 5 (Publish integration, tests, and changelog)

## What was built

### 1. Backend Publish Integration & Batch Endpoint
- **`backend/src/repositories/social_repository.py`**: Added `campaign_id: Optional[str] = None` keyword argument to `create_post`.
- **`backend/src/services/social_service.py`**:
  - `create_post`: Defaults `caption`, `hashtags`, and `title` from `CampaignRepository.get_clip_content(clip_id, provider)` when not explicitly provided, and persists `campaign_id` on the post.
  - `create_posts_batch`: Validates each post individually (never all-or-nothing), checks for media and account existence, rejects unresolved `{{mention.*}}` placeholders with clear error messages, supports schedule staggering (`stagger_seconds`), and returns `{"accepted": [...], "failed": [...], "total": ...}`.
- **`backend/src/api/routes/social.py`**: Added `POST /social/posts/batch` endpoint.
- **`backend/src/services/social_content/generation.py`**:
  - Implemented 5-clip batching (`CAPTION_BATCH_SIZE = 5`) for task-level generation with automatic per-clip fallback on any batch error.
- **Backend Tests**: 4 unit tests in `backend/tests/unit/test_social_service.py` and 2 batch generation tests in `backend/tests/unit/test_social_content_generation.py`. 140/140 backend unit tests passing in Docker.

### 2. Frontend Multi-Select & Matrix Review
- **`frontend/src/lib/campaigns.ts`**:
  - Added `ClipSocialContent` typing with `SocialProviderId`.
  - Added `findPlaceholders(text)` utility detecting `{{mention.<platform>}}` placeholders.
- **`frontend/src/components/app/clip-wall.tsx`**:
  - Added `selected?: boolean` and `onSelect?: (selected: boolean) => void` to `ClipTile`.
  - Added selection checkbox overlay on clip tiles with adjusted top badge positioning.
- **`frontend/src/app/tasks/[id]/page.tsx`**:
  - Added multi-clip selection state (`selectedClipIds`), select-all, and deselect-all controls.
  - Floating batch selection bar appears at the bottom with clip count, Clear, and Publish button (opens strictly from clip selection — no top toolbar button).
  - Mounted `<MatrixReviewDialog>` connected to the task's active connections and providers.
- **`frontend/src/components/app/matrix-review-dialog.tsx`**:
  - `max-w-5xl` modal showing rows for selected clips × connected platforms.
  - Pre-fills from `/api/tasks/{taskId}/social-content`, incorporating existing generated content while preserving user edits (`userEdited: true`).
  - Editable title, caption, hashtags, privacy level, and scheduled time per row.
  - Inline badges for stale copy and unresolved mention placeholders.
  - Disables publish submission if unresolved placeholders remain or platform character limits are exceeded.
  - Per-row AI copy regeneration with polling.
  - Schedule and staggering options (stagger posts by 5 minutes).
  - Submits via `/api/social/posts/batch` and tracks accepted/failed status per row.
- **`frontend/src/components/clip-publisher.tsx`**:
  - Multi-platform tab switcher when accounts across different platforms are selected.
  - Fetches existing clip social content on open and sets per-platform copy.
  - Displays stale badges and unresolved placeholder warnings.
  - Regenerates per platform and sends customized copy per account.

### 3. Localization & Message Catalogs
- Added translation strings for all new keys in `social.json` across all 6 locales (`en`, `de`, `es`, `id`, `pt`, `zh`).
- Added `selectClip` in `task.json` across all 6 locales.
- Added `campaigns` to `NAMESPACES` in `frontend/src/i18n/config.ts`.
- Populated `titlePlaceholder` in `campaigns.json` across all 6 locales.
- Validated via `frontend/src/i18n/messages.test.ts` and `frontend/src/i18n/config.test.ts`.

### 4. Changelog & Quality Verification
- Added user-visible entry under today's date in `CHANGELOG.md`.
- `CHANGELOG.md` validated via `frontend/src/lib/changelog.test.ts`.
- Frontend unit tests added and passing:
  - `frontend/src/components/app/matrix-review-dialog.test.tsx`
  - `frontend/src/lib/campaigns.test.ts`
  - `frontend/src/components/clip-publisher.test.tsx` (23/23 passing)
  - `frontend/src/components/app/clip-wall.test.tsx` (22/22 passing)
  - `frontend/src/app/tasks/[id]/page.test.tsx` (10/10 passing)
- `make check` (`eslint src --max-warnings 0` + `prisma generate` + `tsc --noEmit`) passes cleanly with 0 errors and 0 warnings.
