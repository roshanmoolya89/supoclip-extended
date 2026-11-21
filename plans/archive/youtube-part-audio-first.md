# Audio-first highlights for YouTube source parts

- **Status** Completed
- **Date** 2026-11-21

YouTube highlight jobs for a time range or a fixed batch part can download only audio during transcription and analysis. The existing highlight extractor selects the cuts. The worker fetches video around those cuts and maps the saved word timings onto the assembled file. Audio and video share the download budget. Incompatible media can use the existing part download, and retries restore the transcript and analysis from the task checkpoint.

Live media verification cut 45.000 seconds of audio at hour four of a long YouTube recording, then fetched and assembled an exact 20.000 seconds of video for a sample cut. Focused backend runs passed 131 and 29 tests with some shared cases. The latter included five PostgreSQL batch tests. Four changelog tests passed and the entry appeared on the local changelog. The paid path was tested with mocked providers.

Whole-recording transcript reuse and context across fixed batch boundaries are tracked in the active transcript plan.
