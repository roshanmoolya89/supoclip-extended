# Plan: Instagram Reels Publishing Integration (Robust & Production-Ready)

- **Status**: Completed
- **Created**: 2026-11-17
- **Completed**: 2026-11-17
- **Owner**: Agent
- **Target Branch**: main

## Overview
Integrate Instagram Reels publishing with the existing SupoClip backend, worker queue, and frontend UI. This plan addresses all concurrency, lifecycle, API rate-limiting, video validation, and networking requirements to achieve the same production quality and operational reliability as YouTube Shorts.

---

## Key Architecture & Gap Resolutions

### 0. Media hosting decision: local tunnel for initial testing; defer R2
- **Default development path: local file + public HTTPS tunnel.** Instagram's `video_url` flow requires Meta to fetch the file from a publicly reachable URL; `localhost`, LAN IPs, and ordinary local Nginx are not reachable from Meta. Nginx only helps if exposed through a public IP/domain and HTTPS, with network ingress configured.
- A tunnel such as Cloudflare Tunnel or ngrok exposes a local HTTP endpoint without router port forwarding. Keep the app, tunnel, and source file available until the Instagram container reports `FINISHED` or terminal failure. Meta's fetch is asynchronous and has no documented 10–15 minute SLA. The machine is no longer needed for the media fetch after `FINISHED`, but the backend worker must remain available to call `media_publish` and resolve status.
- **Defer Cloudflare R2 for this testing phase.** It requires subscription/billing setup even with a free monthly allowance. Revisit only if the tunnel is unreliable or hosted testing is needed.
- **Do not require `rupload` in this plan.** The existing provider uses Instagram Login (`graph.instagram.com`) and URL ingestion. Verify a direct-upload flow for this exact login/API flavor from current Meta docs and an account-level prototype before including it.


### 1. Atomic Status Transitions & Duplicate Prevention
- **The Risk**: In distributed deployments with multiple workers (or concurrent cron poll ticks), two workers seeing a container with `status_code == "FINISHED"` could both call `media_publish` simultaneously, creating duplicate Reels on Instagram.
- **The Fix**:
  - Implement atomic database locking in [`backend/src/repositories/social_repository.py`](../../backend/src/repositories/social_repository.py):
    ```sql
    UPDATE social_posts
    SET pending_status = 'publishing_container',
        updated_at = NOW()
    WHERE id = :id 
      AND status = 'publishing' 
      AND pending_handle = :container_id
      AND (pending_status IS NULL OR pending_status = 'in_progress')
    RETURNING id;
    ```
  - Exactly one worker wins the execution right to call `complete_publish()`. If another worker attempts to process the post, the row update returns null and it immediately skips it.
  - **Validation gate:** inspect the actual migration/schema and repository methods before coding. Do not copy this SQL verbatim: `pending_status` is not established. Choose an added migration/field or compare-and-set using existing persisted state, then test two concurrent claims against the repository/database test setup.

### 2. Comprehensive Container Status Handling
- **Status Lifecycle**:
  - `IN_PROGRESS`: Video is downloading/transcoding on Meta's servers. Continue polling.
  - `FINISHED`: Container is ready. Atomically lock and call `POST /me/media_publish`.
  - `PUBLISHED`: Handle only if the current Instagram Login API documents/returns this state for media containers. Do not assume it can recover a lost `media_publish` response; determine how to retrieve the resulting media ID first. Never call `media_publish` blindly after an ambiguous timeout.
  - `ERROR`: Video processing failed on Meta's side. Extract specific error message and mark post as `failed`.
  - `EXPIRED`: Container expired (Meta containers expire after 24 hours). Mark as `failed` with a clear explanation prompting the user to retry.
- **Hard Timeout**: Bounded polling window (e.g. 45 minutes) so stuck containers never stall worker queues.

### 3. Privacy Handling: Follow Account Settings (No Parameter)
- **Clarification**: Unlike YouTube (`public`, `unlisted`, `private`), Meta's Instagram Graph API has no privacy parameter. Visibility follows the Instagram account's settings (and Professional accounts are public).
- **UI & Service Alignment**:
  - In [`frontend/src/components/clip-publisher.tsx`](../../frontend/src/components/clip-publisher.tsx), hide the privacy selector when publishing exclusively to Instagram, or display an informative read-only badge: *"Follows Instagram account visibility"*.
  - In backend adapter, omit privacy parameters completely.

### 4. Account Type & Permission Validation
- **Requirement**: Meta requires an **Instagram Professional (Business or Creator)** account. Personal accounts will fail API publishing.
- **Permissions Required:** use the Instagram Login permission names from Meta's current docs. In particular, Instagram Login uses `instagram_business_content_publishing`; don't substitute the similarly named `instagram_business_content_publish` permission from other Instagram API flows. Verify enabled permissions in the Meta app dashboard.
- **Preflight & User Feedback**:
  - Profile connection preflight checks `account_type` in `fetch_profile()`.
  - For personal accounts, raise a clear error with guidance: *"Instagram API publishing requires a Creator or Business account. Switch your account type in the Instagram mobile app under Settings > Account type and tools."*
  - Display account type in [`frontend/src/app/settings/social/page.tsx`](../../frontend/src/app/settings/social/page.tsx).

### 5. API Rate Limiting & Clean Error Surfacing
- **Constraint**: Meta enforces a rolling 24-hour publishing limit per Instagram account (as returned by Meta for the account/app context; do not hardcode an estimate).
- **Handling**:
  - Parse structured Meta error `code`, `error_subcode`, and `is_transient`. Confirm observed publish-limit codes before mapping. Meta documents `80002` as too many calls to the Instagram account; do not label every rate-limit response as a daily publishing cap.
  - Give users a clear, actionable message and classify transient throttling separately from permanent limits so workers do not loop.

### 6. Media Ingestion: URL Fetch (Local tunnel for initial testing)
- **Local development:** expose rendered media through a temporary public HTTPS tunnel. Keep the app and tunnel online through container readiness; do not assume Meta fetches within a fixed interval.
- **R2:** deferred. If needed later, add an R2-compatible storage adapter after checking billing setup, URL accessibility, expiry, and cleanup.
- **Direct binary upload:** out of scope until verified for this Instagram Login flow against current Meta documentation; do not assume Facebook Login `rupload` instructions apply.

### 7. Pre-Upload Video Specification Validation
- Meta's container errors (`status_code == "ERROR"`) are notoriously generic.
- Validate video specifications locally with `ffprobe` before initiating container creation:
  - **Validation gate:** record a current Meta source and date for every enforced limit. Separate documented hard limits from recommendations. Do not ship guessed values (including 9:16-only, duration, codec, fps, or size) or reject audio-less clips without a documented requirement. Cover exact boundaries and missing/corrupt ffprobe output in tests.

### 8. Token Lifecycle & Expiration Safeguards
- Meta long-lived tokens last 60 days.
- Refresh is permissible once a token is > 24 hours old.
- Handled automatically by `social_service.py` with a 7-day proactive refresh window (`expires_at - now < 7 days`).

---

## Detailed Step-by-Step Implementation Tasks

### Phase 0: Reuse and verify the existing Socials OAuth connection flow
- The intended user experience is the existing **Settings → Socials → Connect Instagram** button, followed by Meta's authorization screen and an automatic callback to SupoClip. Do not build a separate/manual token-paste flow.
- Existing code already contains the Instagram Login provider, scopes, OAuth state/callback handling, token exchange/refresh, and Socials Connect UI. First trace and test this path; modify it only to fix a demonstrated gap.
- Operator setup required once per development environment: configure `INSTAGRAM_APP_ID` and `INSTAGRAM_APP_SECRET` (or the supported `META_APP_ID` / `META_APP_SECRET` aliases) in the local environment; set `SOCIAL_OAUTH_REDIRECT_BASE_URL` to the public HTTPS tunnel origin if the callback must return through that tunnel; register the exact callback URL `/api/social/callback/instagram` in the Meta app; enable Instagram Login and request the scopes used by this code. Never put app secrets in frontend config or commit them.
- The video media URL and OAuth callback URL have different jobs. Keep the tunnel origin stable during the OAuth round trip and media fetch. A tunnel URL change requires updating the redirect URI in Meta settings and restarting/reconfiguring the app.
- User test steps after implementation: ensure the account is Creator or Business; open Settings → Socials; click Connect for Instagram; approve the Meta permission screen; confirm redirect back to SupoClip and that the account appears as connected with the expected username/type; then publish a demo clip and record the container timing. A Meta app in development mode may require the account to be added as an app tester/developer/admin; verify the app's current role/access setup if authorization is denied.
- **Acceptance gate:** the existing Connect button must complete OAuth and persist a usable connection before publishing work is considered end-to-end ready. If the OAuth flow already works, record that verification rather than rewriting it.

```mermaid
flowchart TD
    A[Start: Pre-Upload Validation] --> B{Valid per confirmed Meta specs?}
    B -- No --> C[Fail Fast with Actionable Error]
    B -- Yes --> D[Serve file through local HTTPS tunnel]
    D --> E[POST /me/media with video_url]
    E --> H[Record pending_handle = container_id in DB]
    
    H --> I[Worker Polls GET /{container_id}]
    I --> J{status_code?}
    J -- IN_PROGRESS --> I
    J -- ERROR/EXPIRED --> K[Mark Post Failed with Details]
    J -- PUBLISHED --> L[Resolve media_id & Mark Published]
    J -- FINISHED --> M[Atomic Lock: UPDATE WHERE status=publishing]
    M -- Won Lock --> N[POST /me/media_publish]
    M -- Lost Lock (Concurrent Worker) --> O[Skip - Duplicate Prevented]
    N --> P[Fetch Permalink & Mark Published]
```

### Phase 1: Pre-Upload Video Validation
- First verify and document current Meta constraints for the Instagram Login flow; do not implement guessed limits.
- Create `validate_instagram_video(file_path: str) -> None` in [`backend/src/social/instagram.py`](../../backend/src/social/instagram.py) using `src/media/ffmpeg.py` probe helpers.
- Implement only limits confirmed in Phase 1; the prior duration, codec, ratio, and size values were unverified and must not be treated as requirements.

### Phase 2: Refactor `InstagramProvider` with URL ingestion & container hooks
- In [`backend/src/social/instagram.py`](../../backend/src/social/instagram.py):
  1. `start_publish()`:
     - Use `public_media_url` served through the local HTTPS tunnel as `video_url` for the initial implementation.
     - Keep the URL available until Meta has fetched the media and the container reaches terminal status.
     - Return `container_id` as a pending handle without blocking a worker in a polling sleep loop.
  2. `check_container_status()`:
     - Handles `IN_PROGRESS`, `FINISHED`, `PUBLISHED`, `ERROR`, and `EXPIRED`.
  3. `complete_publish()`:
     - Triggers `media_publish` and resolves permalink.
  4. Error mapping:
     - Map Meta rate limit error codes to clean user-friendly messages.

### Phase 3: Service & Concurrency Protections
- In [`backend/src/repositories/social_repository.py`](../../backend/src/repositories/social_repository.py):
  - Add an atomic lease/transition to claim a ready Instagram container before `media_publish`. Inspect schema first: `pending_status` is not currently established in this plan. Model ambiguous publish outcomes so a timeout cannot trigger a blind duplicate publish.
- In [`backend/src/services/social_service.py`](../../backend/src/services/social_service.py):
  - Integrate atomic lock in `resolve_pending_post()`.
  - Handle `PUBLISHED` status gracefully on retries.

### Phase 4: Frontend UI Enhancements
- In [`frontend/src/components/clip-publisher.tsx`](../../frontend/src/components/clip-publisher.tsx):
  - Conditionally disable or hide the privacy dropdown for Instagram destinations with helper tooltip: *"Follows Instagram account visibility"*.
- In [`frontend/src/app/settings/social/page.tsx`](../../frontend/src/app/settings/social/page.tsx):
  - Surface account type (Creator / Business badge) and show account requirements hint.
- In [`frontend/src/components/landing/publish-section.tsx`](../../frontend/src/components/landing/publish-section.tsx):
  - Set `{ provider: "instagram", live: true }`.

### Phase 5: Verification & Automated Tests
- Comprehensive unit tests covering:
  - Video validation boundaries and confirmed hard failures, audio-less video, plus missing/corrupt ffprobe output.
  - Provider contract: create returns a pending handle; polling handles documented processing, ready, error, expired and unknown states without sleeping in a worker.
  - Concurrent ready-container claim: only one caller can invoke `media_publish`.
  - Ambiguous `media_publish` timeout: preserve state for reconciliation/manual retry; never blindly auto-publish again.
  - Retry classification: bounded retry for transient errors, permanent failure for media/permission errors, no blind retry for unknown publish outcomes.
  - Local HTTPS URL serves expected video bytes/content type and remains available through container readiness.
  - Pending container resumes after a worker restart from persisted state.
  - Manual account test: record timestamps for container creation, first processing status, `FINISHED`, and publish completion, plus clip size/duration and tunnel provider. Keep the tunnel and machine online until `FINISHED`; this measures actual timing without assuming a 10–15 minute SLA.
  - Verify interrupted tunnel behavior produces a clear, recoverable failure. R2 and direct binary upload are deferred.
  - Rate-limit mapping based on structured errors confirmed for this API flow.

## Implementation Guardrails and Acceptance Criteria
- Keep initial scope to Instagram Login and a local HTTPS tunnel. R2 and binary upload remain deferred.
- Before coding, map planned operations to existing provider/service/repository interfaces and migrations. Preserve YouTube and TikTok behavior; use provider capabilities where practical.
- Move Instagram's long polling out of synchronous `InstagramProvider.publish()` into the existing persisted pending-post lifecycle. Use bounded polling/backoff and persist enough state to resume after restart.
- Do not add a database field without its migration and matching model/repository reads and writes.
- Do not mark Instagram live on the landing page until a real test account completes an end-to-end publish and permalink verification.
- Done means lifecycle/concurrency/retry tests pass, changed-area lint/type checks pass, a manual tunnel test publishes a Reel and records timings, and changelog/session/backlog are updated per repository instructions.


## Verified operational assumptions (2026-11-17)
- Meta URL ingestion is asynchronous; there is no 10–15 minute fetch guarantee. Keep a tunnel-hosted source reachable until the container reaches `FINISHED`. Keep the backend worker running to publish and resolve status.
- Local Nginx alone does not create public reachability. It needs a public IP/domain, HTTPS, and network ingress; a tunnel is simpler for development.
- R2 investigation is deferred by the current decision; if reconsidered, check current pricing, billing requirements, URL constraints, and public-domain limits before implementation.
- Source reference for publishing limits: [Meta publishing-limit endpoint](https://developers.facebook.com/docs/graph-api/reference/shadow-ig-user/content_publishing_limit/).
