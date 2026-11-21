# Shared transcript for long YouTube highlights

- **Status** Completed and enabled locally
- **Started** 2026-11-21

## Phase 1 — Audio-first source parts

- [x] Fetch timed audio, reuse the existing highlight extractor, and fetch only the selected video ranges. Verify caption timing and checkpoint reuse. [Completed work](../archive/youtube-part-audio-first.md)

## Phase 2 — Durable shared transcript

- [x] Persist word-timed audio windows in PostgreSQL, with bounded overlap at transcription seams. Resume completed windows after an interruption and stop on batch cancellation.
- [x] Keep exact user ranges and existing batches compatible. Leave the prior worker path available for unsupported sources and workflows.

## Phase 3 — Cross-boundary selection and rendering

- [x] Run the existing highlight extractor on the merged timestamped text. Save its successful windows and final picks. Assign each clip to one fixed part, including clips that cross a boundary.
- [x] Dispatch parts after the plan is persisted. Fetch selected video ranges and preserve original timestamps, subtitles, retries, and charging. Mark parts with no selected clips as complete.

## Phase 4 — Verification and local rollout

- [x] Exercise recovery, cancellation, and a clip spanning a boundary. Verify the download path with public or demo media, run focused suites and the changelog test, and enable the feature on the local worker.
- [x] Archive the completed plan and update the backlog and session handoff.

## Verification

- The integration suite verified the PostgreSQL plan and dispatch gate, cancellation, checkpoint reuse for transcription and LLM windows, configured YouTube captions without paid speech-to-text, and one clip with aligned words and source timestamps across a fixed boundary.
- The local worker assembled an exact 20.000-second playable section crossing the four-hour mark of a public YouTube source. The real media check used a sample highlight and did not run a paid generation of the full recording.
- 167 focused backend unit tests, 18 PostgreSQL integration tests, five frontend tests including the changelog, the mobile planning-status Playwright smoke, and `make check` passed. The changelog entry appeared on the local site.
- `YOUTUBE_SHARED_BATCH_TRANSCRIPT=true` is enabled in the local Compose environment. The API and worker were reloaded with an empty queue and are healthy. The repository default is off for other environments.
