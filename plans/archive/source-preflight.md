# Early source validation in the composer

- **Status** Completed. Archived on 2026-11-22.
- **Implemented and verified** 2026-11-19.

## Implemented behavior

- The composer checks supported links after paste, blur, or a short typing delay. It shows verified duration, estimates for long recordings split into parts, a link to range selection, and a retry action for temporary errors.
- Browser metadata supplies provisional upload duration. The task API verifies the uploaded file and applies current workspace billing, source limits, and ownership checks.
- Verified link probes are cached for two minutes by authorized user, exact URL, and source limit. The composer ignores stale responses after the source changes.
- The composer distinguishes an in-progress recording with a growing duration from a finished recording and distinguishes the configured server ceiling from plan limits.

## Recorded verification

- Passed 67 focused backend tests, 53 frontend tests, four targeted browser scenarios, and `make check`. The local changelog showed the entry.
- The local composer verified a long public Twitch recording, estimated each supported split size, and opened the processing dialog. A repeat preflight used the cached result. The API also verified a demo upload.
- Follow-up checks passed 134 backend regression tests, 20 frontend changelog and billing tests, and `make check`. Browser verification covered a growing Twitch recording and a finished VOD. PostgreSQL integration verified selecting a range more than 24 hours into a completed synthetic VOD.

The [natural-break planner](../active/source-preflight-and-smart-splits.md) is a deferred follow-up. The [shared YouTube transcript workflow](shared-youtube-transcript.md) has its own completed plan.
