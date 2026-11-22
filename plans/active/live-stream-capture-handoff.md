# Handoff for the live extraction prototype

**Date** — 2026-11-22  
**State** — Uncommitted prototype in the working tree. The user asked for investigation, planning, and this handoff first. Implementation is paused.  
**Next document** — [Implementation plan for rolling windows, existing clip jobs, and batch discovery](live-stream-capture.md). The file below describes the earlier single-recording prototype.

## What is already in the working tree

| Area | Current prototype |
| --- | --- |
| [`backend/src/live_stream.py`](../../backend/src/live_stream.py) | Resolves a current broadcast with yt-dlp, selects capped HLS formats, and records with FFmpeg. It handles a combined rendition or builds a temporary HLS master description for separate video and audio. It starts near the live edge and uses a 120-second test default, with cancellation, duration and file-size checks, and an HTTP proxy route. |
| [`youtube_utils.py`](../../backend/src/youtube_utils.py), [`stream_source.py`](../../backend/src/stream_source.py), [task routes](../../backend/src/api/routes/tasks.py) | Propagate confirmed live status, recognize bare Twitch channel URLs, and store a broadcast ID in task metadata. The preflight reports the proposed capture length and the prototype rejects range and split requests for live sources. |
| [`task_service.py`](../../backend/src/services/task_service.py), [`source_repository.py`](../../backend/src/repositories/source_repository.py) | Capture in the queued worker and publish a task-scoped upload reference. After capture, a transaction points the source at the recording and preserves the broadcast link in metadata. The worker uses the saved recording on retry. Local storage follows the upload path and shared storage uses the media bucket. |
| Frontend, docs, release note | The composer accepts Twitch channels and shows the prototype's two-minute capture copy. The working tree also has the associated locale, help, and changelog edits. Revisit the copy after the capture policy is agreed. |
| Tests | [Live HLS tests](../../backend/tests/unit/test_live_stream.py), live admission and retry tests, and a [composer Playwright smoke](../../frontend/e2e/polish.spec.ts) with mocked APIs. |

## Evidence at the pause

- A six-second public broadcast capture succeeded on each platform. Real YouTube extraction returned separate audio and video playlists. The FFmpeg handoff needed both.
- 223 focused backend tests passed in a disposable Compose worker, including real FFmpeg against rolling loopback HLS feeds. 33 frontend unit tests, lint, typecheck, and one mocked composer browser test passed.
- The two-minute Twitch attempt returned a generic capture/download error. Its root cause is unknown. The two-minute YouTube attempt was stopped when the user paused the work. Full-duration success against either platform, shared-bucket persistence, and a live-source-to-clip run remain unverified.
- The disposable smoke worker was stopped. The prototype has no commit, PR, deployment, or database migration.

## First task after assignment

Reproduce and classify the full-window Twitch failure with a permitted active broadcast. Compare against the pinned upstream yt-dlp downloader from the same network. Capture the failure stage, elapsed time, and a sanitized FFmpeg error category. Preserve signed playback URLs, proxy credentials, and real record identifiers in private operator context. Then finish the full-window YouTube check from the intended hosted egress and compare the approved routes. Phase 1 in the design plan also covers cadence, timestamp normalization, spend, and the signoff required before Phase 2. Follow the priority order in the current session.

Focused check commands already used:

```bash
docker compose run --rm --no-deps \
  -v "$PWD/backend/src:/app/src:ro" -v "$PWD/backend/tests:/app/tests:ro" \
  --entrypoint /app/.venv/bin/python worker -m pytest -q --no-cov \
  tests/unit/test_live_stream.py tests/unit/test_stream_source.py \
  tests/unit/test_duration_unavailable_preflight.py tests/unit/test_task_service.py \
  tests/unit/test_youtube_utils.py tests/unit/test_youtube_geo_propagation.py
pnpm --dir frontend exec vitest run src/lib/video-upload.test.ts src/lib/changelog.test.ts
pnpm --dir frontend exec playwright test --config playwright.polish.config.ts polish.spec.ts -g 'Twitch live link'
make check
```

## Working-tree ownership

Start with `git status --short` and `git diff`. The tree also contains a published-badge follow-up in the task repository, social publishing integration test, and badge plan. The changelog and current session include edits from both tasks. Preserve those changes while reviewing or modifying the live extraction prototype.
