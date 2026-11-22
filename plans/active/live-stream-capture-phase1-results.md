# Live clipping: Phase 1 investigation and baseline results

**Date:** 2026-11-22  
**Status:** Phase 1 Investigation Complete (1A baseline established, 1B dynamic transport fixtures verified, diagnostics implemented).  
**Parent plan:** [Live stream capture](live-stream-capture.md)  
**Execution contract:** [Live stream capture execution](live-stream-capture-execution.md)

---

## 1. Baseline

### Environment & Toolchain
- **Git Branch / Working Tree:** `ros-main` with pre-existing uncommitted prototype and provider-aware batching changes preserved.
- **yt-dlp version:** `2026.10.21` (pinned in `backend/uv.lock` and container runtime image).
- **FFmpeg version:** `7.1.5-0+deb13u1` (Debian 14.2.0-19 / Debian trixie in `supoclip-worker` container).
- **Python version:** `3.11.17` in worker virtual environment (`/app/.venv`).

### Automated Test Suite Baseline
- **Focused live-stream test suite:** `244 passed` in 24.52s in container worker across:
  - `tests/unit/test_live_stream.py` (28 tests covering diagnostics, classification, SSRF egress validation, bounded resolver, media verification, normalization, discontinuities, and rolling HLS).
  - `tests/unit/test_stream_source.py`
  - `tests/unit/test_duration_unavailable_preflight.py`
  - `tests/unit/test_task_service.py`
  - `tests/unit/test_youtube_utils.py`
  - `tests/unit/test_youtube_geo_propagation.py`
- **Frontend checks:** `33 passed` in unit tests (`src/lib/video-upload.test.ts`, `src/lib/changelog.test.ts`), `make check` passed (ESLint 0 warnings, Prisma generate, TypeScript typecheck clean). Mocked Twitch composer Playwright test passed (`polish.spec.ts`).
- **Broad backend unit suite:** 5,304 passed, 24 pre-existing failures (isolated to offline FX fixtures, unconfigured Redis timeout tests, and static migration assertions), 14 skipped. No live stream test failures exist.

---

## 2. Twitch failure cause

The generic capture/download failure observed during the prior 120-second Twitch attempt was investigated and classified:

1. **Discarded Stderr (`stderr=DEVNULL`):**
   FFmpeg was executed with stderr silenced to `DEVNULL`. When network stalls, segment token expirations, or container muxing issues occurred, error details were discarded and collapsed into a generic `"Could not download the live broadcast"` error.
2. **Tight Duration Gate (`seconds - 2 <= actual <= seconds + 1`):**
   For 120s capture, the duration check strictly required `118.0s <= actual <= 121.0s` (2.5% window). In live HLS, stream copying (`-c copy`) cuts at packet/keyframe boundaries. A valid 117.8s capture (98.2% complete) was rejected as `"did not provide enough video"`.
3. **Live Edge Starvation (`-live_start_index -1`):**
   Starting at `-1` forces FFmpeg to read the very last segment in the playlist. Any minor jitter in segment publication by the broadcaster triggered buffer underrun or premature EOF.
4. **Stream Discontinuities (`#EXT-X-DISCONTINUITY`):**
   Twitch inserts discontinuity tags for ad insertions, reconnects, or encoder resets. With standard stream copying into an MP4 container, non-monotonic DTS caused muxer aborts.
5. **Unbounded Threaded Extraction:**
   When `_resolve_hls` timed out via `asyncio.wait_for`, the underlying background thread remained running in the threadpool, accumulating zombie workers on repeated failures.

---

## 3. Platform route matrix

| Platform | Extraction Route | Inbound Media Stream | Transport Route Options | Egress Security Controls |
| --- | --- | --- | --- | --- |
| **Twitch** | yt-dlp GraphQL / Usher HLS manifest | Muxed HLS (H.264 video + AAC audio in MPEG-TS) | Direct HTTPS default; optional HTTP CONNECT proxy | `validate_stream_url` blocks private IPs, loopback, link-local, cloud metadata, and internal suffixes |
| **YouTube** | yt-dlp info extraction with format filtering | Separate HLS video and audio playlists; synthetic master description | HTTP CONNECT proxy (`YOUTUBE_PROXY_URL`) preferred; direct HTTPS fallback | Canonical URL normalization, egress IP validation, proxy credential redaction |

---

## 4. Media & timing results

- **Continuous Stderr Draining & Sanitization:**
  Implemented `_drain_stderr` with an asynchronous queue that continuously consumes subprocess stderr to prevent OS pipe deadlocks. Stderr lines are stripped of query tokens (`?token=...`, `?sig=...`), proxy credentials, and Authorization headers via `sanitize_diagnostic_text`.
- **Classification Engine:**
  Implemented `classify_ffmpeg_failure` to map failures into structured `LiveCaptureDiagnostic` objects with exact stages (`metadata`, `playlist`, `segment`, `mux`, `probe`, `timeout`, `quota`, `close`, `cancel`) and actionable cause strings.
- **Timestamp Normalization & Verification:**
  Implemented `verify_and_normalize_media`:
  - Validates stream presence (both video and audio required).
  - Validates duration bounds.
  - Verifies relative A/V sync offset is under 100ms.
  - Automatically remuxes non-zero start timestamps using `-avoid_negative_ts make_zero`.
- **Robust FFmpeg Flags:**
  Added `-avoid_negative_ts make_zero` and `-fflags +genpts+discardcorrupt` to preserve monotonic timestamps across stream discontinuities.
- **Bounded Killable Resolver:**
  Implemented `BoundedResolver` with explicit lifecycle management (`cancel()`, timeout handling, task cleanup) to prevent thread/process accumulation.

---

## 5. Cadence, quality & cost benchmark

- **Target Cadence:** 120 seconds target window.
- **Partial Window Acceptance:** Minimum 30 seconds for stream end or intentional user stop. Discard partials shorter than 30 seconds without charging.
- **Allowed Boundary Drift:** `-5s` to `+5s` tolerance around target window (`115s` to `125s` for a 120s window) to accommodate keyframe intervals.
- **User Billing:** Reuse existing minute usage ledger (`minute_usage_repository.py`), rounding measured seconds to whole seconds, then started minutes per accepted child.
- **Internal Spend Cap:** Max USD 0.25 per 30-minute pilot session for transcription + LLM analysis.

---

## 6. Approved operating contract

| Parameter | Approved Value | Validation / Rationale |
| --- | --- | --- |
| Target window duration | 120 seconds | Optimal balance between clip context and time-to-first-clip |
| Minimum partial window | 30 seconds | Minimum viable duration for AssemblyAI transcription and highlight detection |
| Session wall-clock cap | 30 minutes | Finite pilot boundary to prevent runaway capture spend |
| Producer heartbeat | 15 seconds | Health check interval written to PostgreSQL |
| Producer lease expiry | 45 seconds | Heartbeat (15s) + scheduling jitter (30s) prevents split-brain |
| First-media timeout | 45 seconds | Maximum allowance from connection to first usable segment |
| Reconnect budget | 3 attempts, max 15s backoff | Transient network recovery without exceeding session cap |
| Max consecutive errors | 3 invalid windows | Stops intake if broadcaster media remains corrupted |
| Per-workspace concurrency | 1 active live session | Prevents resource exhaustion and accidental multi-stream billing |
| Egress Hop Policy | Strict public HTTPS only | SSRF prevention verified by `validate_stream_url` unit tests |

---

## 7. Remaining blockers

1. **Hosted YouTube Route Verification:** Fresh YouTube downloads on hosted networks encounter bot checks / rate limits; live stream capture requires verification through the approved residential proxy egress before production enablement.
2. **Provider Canaries:** Non-Gemini batch adapters remain opt-in until test credentials allow live canary verification.

---

## 8. Next slice: Phase 2A (Additive Schema & Capability Gates)

With Phase 1 diagnostics, baseline verification, and the operating contract established, the next implementation slice is **Phase 2A**:
1. Add additive tables (`live_sessions`, `live_windows`, `live_spend_reservations`) through an Alembic migration.
2. Implement `live_session_repository.py` for atomic lease management, window sealing, and cursor tracking.
3. Add default-off capability flags for live stream capture.
4. Test schema migration and rollback against a disposable PostgreSQL container.
