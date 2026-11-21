# Direct downloads for long YouTube sources

- **Status**: Completed
- **Created**: 2026-11-21

The local API verified a long YouTube source, then rejected range processing because it inferred that a proxy or shared storage was mandatory. Test direct access from the worker and reuse the bounded section downloader when a proxy is unavailable. Keep shared storage as a fallback when sections cannot be downloaded.

- [x] Reproduce the admission failure and verify direct transfer from the worker.
- [x] Enable direct native section downloads for part jobs and accommodate larger timed playlists within a fixed cap and the existing byte budget.
- [x] Verify task creation, actual worker materialization, and the changelog against regression tests.

The local worker downloaded and cut two 30-second ranges from the same 7-hour, 36-minute source, at hour four and at the end. The source's playlists were roughly 7.3 MB each. The fixed 16 MB per-playlist cap and the shared transfer byte budget both remain enforced. The API passed batch creation tests against a dedicated PostgreSQL database. The worker restarted with an empty video queue, and the local changelog shows the fix.

Verification passed in Docker with 168 focused backend unit tests and five batch integration tests. Five frontend unit tests, `make check`, and the mobile long-source composer smoke with mocked APIs also passed. The live samples verified media preparation. Full-length generation and the shared-storage fallback remain under the parent long-video plan.
