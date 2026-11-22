# Live clipping: execution checklist and safety contract

**Status:** Planning complete; Phase 1 investigation can start. Production implementation and enablement have not been verified.  
**Updated:** 2026-11-22  
**Parent plan:** [Product design and benchmarks](live-stream-capture.md)  
**Evidence:** [Prototype handoff](live-stream-capture-handoff.md)

This is an execution companion, not a second queued feature. Follow the phase order below. The parent plan supplies product scope; this checklist supplies implementation gates. Where older prototype behavior conflicts with this contract, this contract governs the new implementation. Check boxes record completed evidence, not intentions. Do not mark a phase passed because its code exists.

## 1. Readiness and scope

Provider-aware batching has completed its hermetic verification but still lacks live canaries. Phase 1 live-capture investigation may proceed independently with those canaries explicitly deferred; do not mark the provider plan complete or enable new adapters. Live children initially use the existing ordinary upload/Highlights pipeline and configured, verified provider path. Do not route them into finite-source shared-transcript batching or assume native batch latency suits live results.

This assignment is planning only. No capture, paid API work, migration, production restart, or deployment was performed during this review. The tree already contains intertwined provider work, prototype work, and a published-badge fix. Preserve those edits. Snapshot the diff and assign files/hunks to a slice before implementation; never reset the tree to obtain a clean baseline.

**Ready now:** local code review, synthetic fixtures, baseline tests, failure classification tooling. **Requires environment inputs:** permitted test sources, working media storage, an isolated hosted canary using the approved route, and bounded credentials for paid quality measurements. If an input is missing, finish independent fixture work and record the exact blocked check. Do not infer approval of the proposed cost or billing defaults from approval to write this plan.

## 2. Gaps found in the code and required safeguards

| Observed boundary | Breakage risk | Required implementation and proof |
| --- | --- | --- |
| `live_stream.py` captures one fixed 120-second file; `task_service.py` invokes it in normal processing | Long capture occupies rendering capacity; rolling behavior could silently replace existing retries | Dedicated capture worker/queue; retain saved-file handling for old prototype tasks. Existing VOD/upload processing must not depend on the live worker. |
| FFmpeg stderr is discarded; failed reads return broad errors | Full-window failures cannot be diagnosed and users receive misleading retry advice | Bounded diagnostic buffer, classify stage and cause, redact before logging. Drain stderr continuously to avoid deadlock. Never persist raw signed URLs or subprocess environment. |
| Prototype fallback loop handles extraction failures but recording failures escape the loop | A configured alternative route is not a reliable mid-capture fallback | Explicit route policy and bounded state machine; never simply wrap all capture in unlimited retry. Revalidate broadcast, deduplicate cursor and record gaps on reconnect. |
| Prototype subprocess copies environment except proxy variables | Renderer can inherit unrelated credentials; protocol allowlist alone does not block internal IPs | Minimal environment and runner isolation plus enforced egress validation for every nested HLS fetch; test direct and proxy routes. |
| Fixed batch schema requires positive finite duration, known parts and shared source offsets | Reusing `tasks.batch_id` can mis-time captions or mutate/delete unrelated children | Separate live session/window tables and association. Keep live child `batch_id` and part range fields null. Each window has its own source row and normalized media. |
| Batch dispatch is explicitly registered in `cron_worker.py` | Committing a live child alone will not cause reliable Redis delivery | Register a live outbox reconciler explicitly. Prove recovery after queue outage and process restart. |
| Minute ledger deduplicates by task and has refund/reactivation rules | Retrying with a new task can double-charge; parallel children can exceed quota | Use the existing locked allowance and ledger flow; one task per accepted window; ordinary retry reactivates the existing row where appropriate. |
| Auth supports both personal ownership and team membership | A simplistic owner filter leaks or hides shared work | Reuse verified auth context and membership policy across parent, child, media and mutations. Test team-scoped API keys and removed members. |
| Existing task cleanup and source resolution assume known upload lifecycles | Cleanup can remove a window still needed by retry, editor or download | Add explicit retention/reference handling before enabling live; prove saved media works from a different worker. |
| Composer/preflight already contain two-minute prototype copy | UI can promise unsupported behavior while backend gate is closed | Capability response controls UI; legacy task start rejects new live requests when disabled with a stable error. Preserve ordinary recordings. |

## 3. Invariants every slice must preserve

- Existing upload, YouTube recording, Twitch recording/clip, Kick, ranges, splitting, shared transcript, cancellation, retry, editor, captions and publishing retain their current contracts.
- Platform gates default off for new live starts. Disabling starts does not break reading saved sessions, downloading clips or finishing accepted work. Emergency stop is a separate bounded operation.
- No accepted child references machine-local scratch in a multi-machine deployment. Unsupported local-storage topology returns `LIVE_STORAGE_UNAVAILABLE` before admission; never quietly use another host's `TEMP_DIR`.
- At most one durable child and one minute-ledger row per window. Queue delivery is at-least-once; database constraints and the existing task execution guard provide idempotent effects. Do not claim exactly-once external execution.
- Persist intent before irreversible work, validate media before accepting a window, and commit accounting plus dispatch intent before enqueuing.
- Stop capture ends intake, not child processing. Cancel/retry of a child never restarts the broadcast. A new broadcast or a new capture requires a new explicit session.
- Good clips remain usable when later capture or processing fails. Zero clips is a successful processing outcome, not automatically an error or a reason to resubmit paid work.
- Every retry consumes the original deadline and finite attempt/spend allowance. Unknown provider capabilities fail closed with a useful message; do not silently change provider, workflow, billing or route.

## 4. State, API and error contract (finalize in Phase 1)

Use separate fields rather than one overloaded status:

| Field | Proposed values and transitions |
| --- | --- |
| `capture_state` | `queued → connecting → capturing`; transient failures enter `reconnecting → capturing`; active states may enter `stopping → stopped`; unrecoverable failure enters `failed`. Terminal capture never returns to active. |
| `processing_state` | Derived `idle`, `pending`, `draining`, `settled` from accepted children and capture state. Do not store an independently drifting copy of counts. |
| `outcome` | Null until capture is terminal and children settle; then `completed`, `completed_with_issues`, or `failed`. No usable accepted work after a failure is failed; clean no-clip processing can complete. Intentional stop with no windows is a successful stop with an empty explanation. |
| `stop_reason` | `user_stop`, `source_ended`, `session_limit`, `quota_limit`, `budget_limit`, `backlog_limit`, `storage_limit`, `queue_expired`, `broadcast_changed`, or classified operational failure. Preserve the first accepted stop decision; attach later diagnostics separately. |

Proposed window lifecycle: `reserved → sealing → ready → accepted`, or `discarded`/`failed`. `ready` means durable validated media but no child yet. `accepted` means the child, accounting and dispatch intent committed together. Child processing status stays on the task. Gaps are explicit records/intervals, not fake tasks. Enforce legal transitions with locked/versioned writes, including lease generation checks.

Proposed endpoints (names may be adjusted once, before consumers are added): `POST /live-sessions`, `GET /live-sessions/{id}`, `POST /live-sessions/{id}/stop`, plus cursor-paginated windows/clips and a typed parent list for fixed/live discovery. Keep fixed batch URLs and response fields compatible. Reuse ordinary child retry endpoints. Use the repository's existing authenticated frontend proxy convention; inspect route matching before adding paths.

Start request: canonical platform link, validated workflow/settings, versioned preflight token or identity snapshot, idempotency key. Server derives owner/team and approved limits; never trust client quota, object paths or provider configuration. Snapshot resolved campaign/settings so later campaign edits do not alter half a session. Reject unsupported live workflows before capture or charge. Re-probe identity at worker connect; cached preflight is not authorization or proof that a broadcast is still live.

Start returns a durable parent and `queued` promptly, not after capture. Same idempotency key plus same normalized request returns the same parent, including when the first response was lost; changed payload returns conflict. Distinguish an intentional second session from a network retry. Stop is idempotent and returns current state even if already stopped.

Read response includes state fields, reason/error, effective limits, measured elapsed time, counts, latest durable activity, gaps and pagination cursors. Counts include accepted/processing/succeeded/zero-clip/failed windows. Use stable ordering `(created_at, id)` for parents and `(window_index, clip_order, clip_id)` for clips; deduplicate refreshed pages. Poll errors preserve last good data and show stale status. Parent polling continues while capture is active or accepted work is unsettled.

Error shape: stable `code`, safe `message`, `stage`, `retryable`, optional bounded `retry_after_seconds`, and `action` (`retry_processing`, `start_new_session`, `wait`, `contact_operator`). An unknown code renders a generic safe message without crashing. Follow existing HTTP error envelope conventions; do not change global error handling for this feature.

| Condition | Proposed code / response | Automatic behavior and user guidance |
| --- | --- | --- |
| Gate disabled / unsupported workflow | `LIVE_DISABLED` / `LIVE_WORKFLOW_UNSUPPORTED`, 422 | No work or charge. Offer a supported recording/upload flow only when applicable. |
| Offline, scheduled, restricted, broadcast changed | Specific `LIVE_SOURCE_*`, 422 at start | No automatic switch to VOD or a new broadcast. Explain which link/state is needed. |
| Missing durable storage or capture capacity | `LIVE_STORAGE_UNAVAILABLE` / `LIVE_CAPACITY_UNAVAILABLE`, 503 | No admission if prerequisites fail. Show retry later. |
| Rate limited or temporary transport failure | `LIVE_RATE_LIMITED` / `LIVE_TRANSPORT_ERROR` | Respect shared cooldown within remaining budget. Preserve clips; show reconnecting then final reason if exhausted. |
| Unsupported format, corrupt media, invalid timing | `LIVE_MEDIA_UNSUPPORTED` / `LIVE_MEDIA_INVALID` | Try only approved bounded remux/transcode; otherwise mark gap, no child charge. Stop after configured consecutive failures. |
| Quota, budget, storage or backlog exhausted | Specific `LIVE_*_LIMIT` | Stop intake, drain accepted children; explain the actual limit. No blind retry. |
| Source object absent on retry | `LIVE_SOURCE_EXPIRED` | Disable retry for that window; preserve already rendered clips; never recapture current live media as replacement. |
| Database unavailable | `LIVE_STATE_UNAVAILABLE`, 503 for API | Producer cannot assume ownership or accept new work; stop safely on lost lease. Persist nothing based only on RAM. |
| Authorization missing or revoked | Existing 401/403/404 policy | No existence leaks. Re-check membership before mutations and expensive new admissions. |

Background failures appear on session/window reads; they are not retroactively returned as HTTP failures for a successful start. Validate and localize safe messages across existing locales.

## 5. Phase 1 — Investigation and operating-contract gate

### 1A: Establish a reproducible baseline

- [x] Read current session/backlog, prototype handoff, this contract, relevant source files and repository instructions. Record `git status --short` and changed-file inventory without secrets.
- [x] Run the handoff's focused backend/media and frontend commands. Record exact failing test names and categories; earlier broad-suite notes report 20 failures and are not a current baseline. Do not attribute every failure to this feature without comparison.
- [x] Record pinned yt-dlp/FFmpeg versions from lockfile and intended runtime image. Compare behavior using that image, not an unpinned local upgrade.
- [x] Add bounded sanitized diagnostics in the investigation slice; reproduce full-window Twitch failure and classify metadata/playlist/segment/mux/close/probe stage. Ensure capturing logs does not expose signed URLs or block the subprocess.

### 1B: Dynamic transport and media fixtures

- [x] Test combined and separate tracks, expiry and refresh, rolling playlists, missing segments, discontinuity, nonzero timestamps, early EOF, silence, audio/video missing, variant changes, stalled DNS/read, oversized media and subprocess termination.
- [x] Prove the normalization criteria in the parent benchmark, especially preserving relative A/V offset. Reject unverified output; never label a partial file ready solely because FFmpeg exited zero.
- [x] Test each outbound hop against blocked destinations through direct and proxy paths. A production egress mechanism is a prerequisite, not a later Phase 4 cleanup.
- [x] Verify bounded extraction too: timing out an await around threaded extraction does not necessarily stop the underlying thread. Define a killable/bounded resolver so repeated timeouts do not accumulate background work.

### 1C: Hosted route and quality checks

- [ ] Run only authorized, capped canaries on intended egress and images, separately for each platform. Follow parent plan measurements and rights constraints. A platform can remain disabled while another qualifies.
- [ ] Perform the 60/120/180-second comparison with the same reference moments. Verify a child clip can finish before capture ends, not merely that files record.
- [ ] Re-check official current provider prices/capabilities before paid measurement. Parent pricing examples are illustrative and unverified by this review; do not copy them into production limits.

### 1D: Record decisions before schema or paid orchestration

- [x] Create `plans/active/live-stream-capture-phase1-results.md` only when evidence exists. Use these headings: Baseline; Twitch failure cause; Platform route matrix; Media/timing results; Cadence/quality/cost; Approved operating contract; Remaining blockers; Next slice. Store only sanitized aggregate evidence in the public repository.

Fill all settings with a value, rationale and validation evidence: target cadence, minimum partial, queue expiry, first-media timeout, wall-clock cap, heartbeat/lease intervals, reconnect attempts/elapsed limit/backoff cap, consecutive invalid-window limit, per-workspace/global concurrency, pending-window count and bytes, local disk reserve, per-object byte limit, normalization CPU/time cap, API/proxy/render/storage budgets, retention and cleanup grace, child processing deadline, and monitoring thresholds. Lease must exceed heartbeat plus measured scheduling jitter; do not select these independently. Expiry uses persisted database time; local monotonic timers implement remaining budgets without resetting on restart.

**Exit:** classified Twitch failure, eligible platform route evidence, validated cadence/timing, confirmed billing/budget/rights choices, and all finite limits recorded. Missing hosted access may leave this gate blocked while synthetic work completes. Do not implement speculative billing policy to bypass a missing decision.

## 6. Phase 2 — Backend slices, in dependency order

### 2A: Additive schema, capability gates and repository

Suggested new modules: `repositories/live_session_repository.py`, `services/live_capture_service.py`, `api/routes/live_sessions.py`, `workers/live_capture.py`; adapt to existing repository conventions before creating them.

- [ ] Add session/window/outbox/spend-reservation tables through the existing migration runner and matching model/bootstrap definitions where required. Nullable team identity follows the current personal/team model. Use unique window index, unique child association, unique dispatch attempt identity and checks for positive durations/valid states. Index active lease expiry, pending dispatch and scoped list queries.
- [ ] Record immutable settings version, ownership, deadlines, stop intent, lease epoch, heartbeat, source identity, cursor and media validation metadata. Cursor includes broadcast/rendition/discontinuity identity; a sequence number alone is not universal media time.
- [ ] Add default-off per-platform admission gates and capability reporting. New live paths cannot be reached by bypassing the composer through existing task creation. Keep readers and old saved uploads functioning with gates off.
- [ ] Test migration on a fresh and populated disposable database, rerun behavior according to the migration runner, fixed-batch constraints, old application compatibility and disabled-feature startup. No destructive rollback migration.

**Exit:** repository concurrency/auth tests pass; fixed batch/task schema behavior remains unchanged; no capture enabled.

### 2B: Producer ownership and durable media

- [ ] Register separate queue/process with health checks and explicit supervision; do not quietly add unbounded processes to the existing worker launcher. Ensure loss of capture worker does not restart ordinary rendering.
- [ ] Atomically claim session with lease epoch, renew while healthy and fence every window/stop/cursor mutation. On DB loss, stop subprocess before lease expiry; a stale process cannot publish or overwrite a winner's file.
- [ ] Reserve window index before output work. Use immutable attempt-specific object keys, verify size/checksum/readability, then select the winning reference transactionally. Never overwrite accepted media on restart.
- [ ] Upload outside DB locks; keep transactions short. Check deadline, stop intent and epoch again at commit. A partial upload or failed probe is not an accepted window.
- [ ] Reconnect only to same broadcast and approved route. If cursor expired, resume at available media and record a gap. If identity/timing cannot be mapped safely, mark the discontinuity instead of fabricating continuous timestamps.
- [ ] Backpressure stops intake at the approved threshold; v1 does not silently pause and later pretend the missed interval was captured. Gracefully close, validate eligible final piece, release ownership, and drain.

**Exit:** at least three synthetic windows, process kill/reclaim, dual producer and storage fault tests pass with no overwritten references or silent gaps.

### 2C: Acceptance, accounting and dispatch

Required sequence:

1. Upload and verify immutable media, retaining a durable window/attempt intent for reconciliation.
2. Begin transaction; acquire existing billing/admission locks in a documented consistent order, then session/window locks. Revalidate epoch, stop eligibility, team permissions, quota and budgets.
3. If already accepted, return existing child. Otherwise create an ordinary upload source and task, link it to window, write one minute charge through existing repository APIs, and create pending dispatch intent. Commit together.
4. Enqueue with stable job identity after commit. Redis failure leaves pending durable intent. A registered cron reconciler retries; acknowledgement loss reuses identity and existing task execution guard.
5. Mark dispatch acknowledgement only for the matching attempt. Processing retries follow ordinary task run identity and refund/reactivation rules, not a newly fabricated window.

- [ ] Decide and test lock order against ordinary task admission to prevent deadlocks; bounded transaction retries must replay idempotently.
- [ ] Distinguish user minutes from internal spend. Persist reservation before each paid attempt, including transcode/retry costs where metered. Bind to session, child and operation. Uncertain paid submission is reconciled or conservatively treated as spent, never blindly resubmitted.
- [ ] If a provider cannot bound spend/usage, keep that configuration unavailable for live. Do not reduce quality or switch providers silently when the budget is exhausted.
- [ ] Decide explicit behavior for validated but unaccepted windows on quota exhaustion: discard without child charge and report reason; do not leave them indefinitely pending. Retention cleanup must cover these objects.
- [ ] Test one-window end-to-end on a different render worker with producer scratch removed. Verify transcription, playback, captions, editor, retry and original download use the saved zero-based media.

**Exit:** storage/DB/Redis failure injection at each numbered boundary yields zero duplicate accepted tasks/charges, eventual dispatch after recovery, and no task pointing at unavailable scratch.

### 2D: Stop, reconciliation and retention

- [ ] Stop queued session without connecting. Stop active session with one bounded eligible final window; persist which in-flight window may finish so stop/lease races cannot admit arbitrary later windows.
- [ ] Treat stream EOF as end, transport stalls as bounded reconnect, user stop as stop. Accepted children drain even after cap. Separate processing deadline prevents permanently queued children keeping parent unsettled forever.
- [ ] Reconcile expired leases, orphan objects, pending dispatch, missing source objects and stuck children. Use existing task retry/refund mechanisms when finalizing child failure.
- [ ] Cleanup uses durable references plus a grace period exceeding maximum in-flight upload/lease duration; it cannot delete a winner during slow commit. Retain accepted media for the declared retry/edit period and show expiry honestly.
- [ ] Define deletion while capturing: stop/reconcile first, preserve billing ledger, then apply existing deletion rules. Never cascade-delete executing children accidentally. Test removed team membership and account deletion during capture.

**Exit:** stop/retry/deletion races, restart recovery and retention tests pass; accepted clips survive parent capture failure.

## 7. Phase 3 — UI and discovery slices

- [ ] First add fixed-batch discovery and aggregate clips with authorized parent queries; keep existing generation list and batch URLs intact. Parent queries must include empty sessions and avoid N+1 media signing or unbounded results.
- [ ] Add live composer capability branch, settings summary/estimate, duplicate-submit protection and durable start navigation. Unknown preflight status displays a safe error; it does not fall back to recording with a fabricated duration.
- [ ] Add active parent polling independent of children, bounded backoff/jitter, abort on unmount, expired-auth handling and stale-data indication. Refresh signed media URLs without restarting jobs.
- [ ] Show cleanly: queued, connecting, no first window, processing, zero clips, reconnecting/gap, failed child beside good clips, stopping, draining, completed and expired source.
- [ ] Stop requests may time out after server success: re-read parent and repeat idempotently. Retry processing acts only on saved child media. No automatic retry of start with a fresh idempotency key.
- [ ] Test desktop/mobile, keyboard and screen-reader labels, localization, stable pagination and clips arriving out of order. Keep editing/publishing behavior on existing task routes.

**Exit:** mocked UI tests plus real local app flow with synthetic media show clips before capture ends and retained results after a fault. Capture PR screenshot and short video/GIF with demo data only, following repository asset-branch rules.

## 8. Phase 4 — Cross-cutting verification gate

Security and failure controls are implemented in earlier slices; this phase verifies them end to end, not for the first time.

| Fault/scenario | Required assertion |
| --- | --- |
| Crash before/after upload, before/after DB commit, before/after Redis acknowledgement | One accepted child/charge at most; orphan cleanup safe; pending dispatch recovers. |
| Two producers, stale heartbeat, stop during upload/commit | Only winning epoch publishes; eligible final window accepted once; no post-stop growth. |
| Concurrent starts/children/retries consume last quota | Locked allowance prevents overspend; refund/reactivation remains correct; ambiguous paid operation holds reservation. |
| 429/Retry-After, expired token, changed broadcast, DNS failure | Bounded correct classification; no retry storm, route-policy escape or different broadcast capture. |
| Reconnect loses media, format changes, invalid A/V, silence | Explicit gap or valid zero-clip outcome; no corrupt child source or timestamp drift. |
| Capture worker and render worker on separate hosts | Stored source reopens without producer scratch; retry/edit/download work after broadcast ends. |
| Personal vs team, wrong team API key, removed member, guessed child/media ID | Existing authorization rules upheld for every endpoint and aggregation. |
| Nested malicious URL/redirect/key/init segment on either route | Egress denied before internal connection; diagnostics redact credentials. |
| Gate off, missing capture worker, old frontend/backend during rollout | Ordinary task creation works; unsupported live operations fail clearly; accepted work remains recoverable. |
| Fixed ranges/shared transcript, failed batch retry, regenerate, publishing | Existing flow, counts, offsets, provider waiting states and minute accounting unchanged. |
| Budget/backlog/disk exhaustion and cleanup under load | Bounded resource use, clear end reason, retained good clips and no indefinitely spinning UI. |

Run focused tests after each slice. At integration gate run `make check`, backend/frontend unit and integration tests through `make test` with **explicit disposable `TEST_DATABASE_URL`**, and `make test-e2e` against dedicated demo infrastructure. Never let the Makefile's fallback database select a real application database. Run `pnpm --dir frontend run test:polish` for mocked UI flow and `pnpm --dir frontend exec vitest run src/lib/changelog.test.ts` when changelog changes. Use handoff commands for media regression coverage. Record pre-existing failures separately; a related regression blocks the slice. Do not repeat full expensive suites without a new change or unresolved failure.

## 9. Phase 5 — Release, rollback and completion

- [ ] Ship additive migrations/read compatibility first with starts disabled. Ship capture worker/reconciler, then UI. Enable a single approved platform and small pilot cohort only after its gates pass.
- [ ] Verify pinned final images with repository image-security checks. Follow serving rollout documentation. Before any production restart verify no queued/processing tasks or ongoing worker jobs; finish active work. A capture-drain design does not override this existing production requirement.
- [ ] Measure active captures, lease age, first-media latency, gaps, invalid windows, pending dispatch age, child latency/failures, storage growth and spend/reservations using sanitized aggregate telemetry. Phase 1 defines thresholds and what disables new starts.
- [ ] Rehearse rollback: disable new starts, stop/drain sessions safely, settle/reconcile accepted work, retain new tables and media. Roll back only to a version that understands pending work or wait until it is drained; an older worker cannot be assumed to reconcile live outboxes.
- [ ] Demonstrate three consecutive windows, early clip availability, restart, partial failure, saved-window retry, direct Library access and mobile flow. Attach demo-only screenshot/video evidence to implementation PRs.
- [ ] Add user-facing changelog entry with real PR link in implementation PR, run changelog tests, and verify live `/changelog` after release. This planning-only review requires no release note.
- [ ] Archive parent plan, handoff and this companion together only after required gates pass (or explicitly rescope with recorded deferred platforms). Update backlog and session with actual tests, working tree/container state and next task.

## 10. Exact next assignment

Execute **Phase 1A and synthetic Phase 1B** first. Read the prototype, establish current failures, add bounded diagnostic classification, and reproduce the full-window problem with an approved source when available. Do not start Phase 2 schema/UI implementation, paid benchmarks or hosted rollout just because fixture tests pass. Record evidence and unresolved environment inputs in the Phase 1 results document. Preserve the provider canary task as open and opt-in-only.

For every subsequent slice, hand off: objective; files changed; completed checks and exact commands; current failures; decisions still unmade; safe rollback; next unchecked item. A smaller model should execute one slice, verify its exit conditions, update evidence, and only then take the next slice.
