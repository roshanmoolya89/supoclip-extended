# Plan for early source validation and smart split points

- **Status** Early validation and shared YouTube highlights complete. Separate natural-break planner deferred.
- **Created** 2026-11-19
- **Depends on** [Long video range selection and splitting](long-video-range-and-splitting.md)

## Decision on 2026-11-21

Reuse the existing highlight extractor, which already analyzes overlapping transcript windows, validates clip lengths, and deduplicates and ranks candidates. Defer the separate natural-break planning stage. For follow-up work on long recordings, prioritize feeding one reusable timestamped transcript into that extractor and fetching only the selected video ranges when the source supports it. Keep word-level data available for precise cuts and captions and send compact timestamped lines to the model. The design below records the earlier proposal.

The [first implementation](../archive/youtube-part-audio-first.md) uses audio first for YouTube highlights in each existing batch part. The [completed shared-transcript phases](../archive/shared-youtube-transcript.md) give new full YouTube highlights batches a shared timeline for extraction and assign each cross-boundary clip to one part. The separate natural-break planner remains deferred.

## 1. Outcome

Show the verified duration beside the source input before the user starts a generation. For long sources, show the choices for processing one section or the full recording in parts. Offer full-video splits that look for natural breaks near the selected 60- or 90-minute part size and preserve enough context to generate highlights that cross a split point.

## 2. Show duration and choices beside the input

1. Reuse the existing authenticated `POST /tasks/source-preflight` route and `validateVideoSourceUrl`. Start the duration check after a valid link is pasted, or after typing stops or the field loses focus. A supported link can still be unavailable, private, or missing a verified duration.
2. Display an inline status with an accessible announcement when verification starts or finishes. Show duration for valid sources. If a source exceeds the server’s current part limit, show the duration, an estimate for each available part size, and a **Choose how to process** action. Keep the normal one-click generation flow for short sources.
3. Cancel stale requests and ignore responses for a replaced link, cleared input, or switched source. Use a short-lived server-side metadata cache scoped to the authorized source so opening the dialog or submitting can reuse the probe. Keep authoritative validation at task creation, including a fresh check when metadata has expired or the source changed.
4. Keep provider errors beside the input and offer retry when metadata is temporarily unavailable. Use browser metadata as a provisional duration for picked files, then verify against the uploaded file on the API. Reuse the uploaded reference if the user chooses a range or split.
5. Reuse the existing range dialog. The user confirms the selected section or split before any processing is queued. Give split counts as estimates when smart boundaries can move.

## 3. Choose natural boundaries within the part limit

1. Add **Split at natural breaks** alongside the existing fixed split. Keep exact user-selected ranges and existing fixed split requests available. Make smart splitting opt-in initially so it can be compared against the fixed workflow.
2. After confirmation, create the batch in a **Choosing split points** state. Run a durable planning job before dispatching any child generations. Reuse the existing range-capable downloaders to read short audio windows near candidate boundaries, starting with up to 90 seconds of lookback. Apply a per-batch byte and time budget. Reuse time-aligned captions when available, and transcribe only these short windows when pause detection alone is ambiguous.
3. Rank feasible boundaries by silence, sentence endings, and topic changes. The heuristic supplies allowed positions and the optional AI step ranks those candidates. Snap the selected time to a validated timestamp. If a window has no usable signal, use a deterministic fixed boundary within the cap and show the fallback on the batch page.
4. Produce ordered, non-overlapping core ranges that cover the recording exactly once. Treat the selected size and server limits as ceilings. A natural break can make a part shorter and change the final count. Reserve room inside the analysis cap for context from adjacent parts. Start with up to 30 seconds on either side and keep context within the original source bounds.
5. Persist the final core ranges, analysis ranges, plan version, and boundary decisions in PostgreSQL before dispatch. Keep the planned intervals stable on retry. A restarted planner must either reuse the persisted plan or commit one complete replacement for an unplanned batch. A cancelled planner must leave the child dispatch queue empty.

## 4. Preserve highlights that cross a boundary

- For a full-recording generation, plan an audio-first path for sources that support bounded audio and video transfers. Reuse a reliable time-aligned transcript if available. Otherwise, transcribe audio windows with overlap and merge their word timings on the source timeline, deduplicating overlapping words. Persist transcript progress so an interrupted job can resume without retranscribing completed windows.
- Pass transcript context across adjacent analysis windows and select complete highlights before fetching video. Size the transcript overlap for the workflow's clip lengths so the extractor can see both the lead-in and the payoff. Download and render the selected source intervals only. The full audio timeline is still needed to find spoken highlights across the recording. Workflows that depend on gameplay, reactions, or other visual-only moments may also need visual analysis.
- Analyze each core with its adjacent context. Keep all offsets in original-source seconds in storage and use part-local offsets inside the existing render pipeline. Allow a highlight to extend into the neighbor’s context when the full clip fits.
- Reuse the full-source start/end times and transcript word spans to match equivalent candidates near a boundary. Give each candidate a deterministic owner based on the primary moment’s timestamp. If both parts find the same moment, render the better complete candidate once. Persist the selection and render key so retries or competing workers cannot create a second clip.
- Handle the case where only one worker finds the moment. Wait for the neighbor’s candidate scan only for clips near their shared boundary. If the neighbor fails or is cancelled, resolve with the available candidate when it covers the complete highlight. Keep other clips available as their parts finish.
- Meter each part’s core minutes using the existing usage ledger. Context and split planning add no duplicate user charge. Download and transcription budgets still count the actual work performed. Retain the existing refund and retry semantics.

## 5. Delivery order and verification

- [x] **Early validation** — The composer verifies supported links after paste, blur, or a short typing delay. It shows duration, long-source part estimates, retry for temporary failures, and a direct link to the existing processing dialog. File estimates come from browser metadata until upload verification. Link probes are cached by user, exact URL, and current source limit for two minutes. The API still checks the current account limits and upload ownership when creating a task.
- [ ] **Smart planner** — Extend `backend/src/source_parts.py`, the task batch repository, and worker dispatch. Verify coverage, hard caps including context, stable fallback, cancellation during planning, and recovery after an interrupted plan or enqueue. Use the existing fixture size of eight hours, plus a source that ends just after a size boundary.
- [ ] **Context and deduplication** — Extend the part media resolver, clip selection, and source map. Use a fixture with a highlighted sentence or payoff crossing a nominal cut. Verify one complete playable clip with original timestamps and aligned captions. Repeat with adjacent workers finishing in reverse order and with one worker failing and retrying. Check that the ledger totals the requested source duration under existing rounding rules.
- [ ] **Rollout** — Keep the smart option behind a rollout flag during verification. Measure planner latency, sample bytes, fallback rate, and duplicate suppression without logging transcripts or signed media URLs. Verify a real Twitch VOD and a supported upload, run `make check` and focused backend/Playwright tests, and add a user-facing changelog entry when implementation ships.

On 2026-11-19 the real local composer checked a 39,140-second Twitch VOD, displayed 11 parts at 60 minutes and eight at 90 minutes, and opened the dialog before submission. A repeat preflight used the cached result, and the API verified a nine-second demo upload. Screenshots and a short recording are in `temp/source-preflight-local/`. The local `/changelog` lists the composer improvement.

A follow-up distinguished the configured server ceiling from subscription limits and added a retryable message for active recordings with a growing duration. The local API and worker now accept completed originals up to 25 hours with the existing three-hour per-part limit. A PostgreSQL integration fixture verified a completed 87,067-second VOD and selected a range beginning at hour 24. The local browser showed the in-progress state for a real growing Twitch recording and opened the range dialog for a completed one. Evidence is in `temp/long-twitch-vod/`.
