# Deferred plan for natural split points

- **Status** Deferred. [Early source validation](../archive/source-preflight.md) and the [shared YouTube highlight workflow](../archive/shared-youtube-transcript.md) are complete.
- **Created** 2026-11-19
- **Depends on** [Long video range selection and splitting](long-video-range-and-splitting.md)

## Decision on 2026-11-21

Reuse the existing highlight extractor, which already analyzes overlapping transcript windows, validates clip lengths, and deduplicates and ranks candidates. Defer the separate natural-break planning stage. For follow-up work on long recordings, prioritize feeding one reusable timestamped transcript into that extractor and fetching only the selected video ranges when the source supports it. Keep word-level data available for precise cuts and captions and send compact timestamped lines to the model. The design below records the earlier proposal.

The [first implementation](../archive/youtube-part-audio-first.md) uses audio first for YouTube highlights in each existing batch part. The [completed shared-transcript phases](../archive/shared-youtube-transcript.md) give new full YouTube highlights batches a shared timeline for extraction and assign each cross-boundary clip to one part. The separate natural-break planner remains deferred.

## 1. Outcome

Offer optional natural breaks near the selected part size while preserving context for highlights that cross a split point. The composer already verifies source duration and offers fixed splits.

## 2. Choose natural boundaries within the part limit

1. Add **Split at natural breaks** alongside the existing fixed split. Keep exact user-selected ranges and existing fixed split requests available. Make smart splitting opt-in initially so it can be compared against the fixed workflow.
2. After confirmation, create the batch in a **Choosing split points** state. Run a durable planning job before dispatching any child generations. Reuse the existing range-capable downloaders to read short audio windows near candidate boundaries, starting with up to 90 seconds of lookback. Apply a per-batch byte and time budget. Reuse time-aligned captions when available, and transcribe only these short windows when pause detection alone is ambiguous.
3. Rank feasible boundaries by silence, sentence endings, and topic changes. The heuristic supplies allowed positions and the optional AI step ranks those candidates. Snap the selected time to a validated timestamp. If a window has no usable signal, use a deterministic fixed boundary within the cap and show the fallback on the batch page.
4. Produce ordered, non-overlapping core ranges that cover the recording exactly once. Treat the selected size and server limits as ceilings. A natural break can make a part shorter and change the final count. Reserve room inside the analysis cap for context from adjacent parts. Start with up to 30 seconds on either side and keep context within the original source bounds.
5. Persist the final core ranges, analysis ranges, plan version, and boundary decisions in PostgreSQL before dispatch. Keep the planned intervals stable on retry. A restarted planner must either reuse the persisted plan or commit one complete replacement for an unplanned batch. A cancelled planner must leave the child dispatch queue empty.

## 3. Preserve highlights that cross a boundary

- For a full-recording generation, plan an audio-first path for sources that support bounded audio and video transfers. Reuse a reliable time-aligned transcript if available. Otherwise, transcribe audio windows with overlap and merge their word timings on the source timeline, deduplicating overlapping words. Persist transcript progress so an interrupted job can resume without retranscribing completed windows.
- Pass transcript context across adjacent analysis windows and select complete highlights before fetching video. Size the transcript overlap for the workflow's clip lengths so the extractor can see both the lead-in and the payoff. Download and render the selected source intervals only. The full audio timeline is still needed to find spoken highlights across the recording. Workflows that depend on gameplay, reactions, or other visual-only moments may also need visual analysis.
- Analyze each core with its adjacent context. Keep all offsets in original-source seconds in storage and use part-local offsets inside the existing render pipeline. Allow a highlight to extend into the neighbor’s context when the full clip fits.
- Reuse the full-source start/end times and transcript word spans to match equivalent candidates near a boundary. Give each candidate a deterministic owner based on the primary moment’s timestamp. If both parts find the same moment, render the better complete candidate once. Persist the selection and render key so retries or competing workers cannot create a second clip.
- Handle the case where only one worker finds the moment. Wait for the neighbor’s candidate scan only for clips near their shared boundary. If the neighbor fails or is cancelled, resolve with the available candidate when it covers the complete highlight. Keep other clips available as their parts finish.
- Meter each part’s core minutes using the existing usage ledger. Context and split planning add no duplicate user charge. Download and transcription budgets still count the actual work performed. Retain the existing refund and retry semantics.

## 4. Delivery order and verification

- [ ] **Smart planner** — Extend `backend/src/source_parts.py`, the task batch repository, and worker dispatch. Verify coverage, hard caps including context, stable fallback, cancellation during planning, and recovery after an interrupted plan or enqueue. Use the existing fixture size of eight hours, plus a source that ends just after a size boundary.
- [ ] **Context and deduplication** — Extend the part media resolver, clip selection, and source map. Use a fixture with a highlighted sentence or payoff crossing a nominal cut. Verify one complete playable clip with original timestamps and aligned captions. Repeat with adjacent workers finishing in reverse order and with one worker failing and retrying. Check that the ledger totals the requested source duration under existing rounding rules.
- [ ] **Rollout** — Keep the smart option behind a rollout flag during verification. Measure planner latency, sample bytes, fallback rate, and duplicate suppression without logging transcripts or signed media URLs. Verify a real Twitch VOD and a supported upload, run `make check` and focused backend/Playwright tests, and add a user-facing changelog entry when implementation ships.
