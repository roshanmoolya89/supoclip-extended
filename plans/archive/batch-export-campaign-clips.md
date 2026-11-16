# Plan: Batch Export for Campaign Clips

- **Status**: Completed
- **Created**: 2026-11-16
- **Completed**: 2026-11-16
- **Owner**: Agent
- **Target Branch**: main

## 1. Context & Objectives
Creators and social media managers generating short-form clips need an effortless way to export their campaign assets. Previously, users could download all raw video files (`GET /tasks/{task_id}/clips/zip`) or transcripts (`GET /tasks/{task_id}/transcripts/zip`), but they had to manually copy-paste per-platform copywriting (titles, captions, hashtags, and mentions) for each clip from the web UI when publishing or scheduling across YouTube, TikTok, Instagram, X, LinkedIn, Threads, and custom destinations.

The objective of **Batch Export for Campaign Clips** is to provide a 1-click batch export that packages:
1. All rendered `.mp4` video clips in sequence.
2. Platform-specific caption copy formatted cleanly into human-readable text files (`captions.txt` / `<platform>.txt`) and structured data (`metadata.json`).
3. Clip transcripts (`transcript.txt`).
4. An overview summary (`campaign-overview.json` / `README.txt`) detailing the campaign name, rules, clip count, and platform breakdown.
5. All packaged in an organized, structured ZIP archive built and streamed on the fly without staging on disk, adhering to SupoClip's zero-disk streaming architecture.

---

## 2. Requirements & Scope

### Backend Requirements:
- [x] **Archive Packaging (`backend/src/clip_archive.py`)**:
  - Extended `ArchiveEntry` to optionally accept in-memory text/bytes `content: bytes | None = None` (allowing unified streaming of both storage files and dynamic text/JSON entries).
  - Added `campaign_archive_filename(title: str | None) -> str` returning `{slugify(title) or 'supoclip'}-campaign-package.zip`.
  - Added `format_clip_captions_text(social_items: list[dict[str, Any]], clip: dict[str, Any]) -> str` generating an easy-to-read text file with formatted headers for each platform (Title, Caption, Hashtags, Mentions, Stale warnings).
  - Added `resolve_campaign_export_entries(...)` to assemble:
    - Clip video: `{clip_folder}/{video_name}`
    - Clean text captions: `{clip_folder}/captions.txt`
    - Per-platform text files: `{clip_folder}/{platform}.txt` (convenient for 1-click drag & drop)
    - Full structured metadata: `{clip_folder}/metadata.json`
    - Clip transcript: `{clip_folder}/transcript.txt` (if present)
    - Root campaign overview: `campaign-overview.json` and `README.txt`
- [x] **API Endpoints (`backend/src/api/routes/tasks.py`)**:
  - `GET /tasks/{task_id}/campaign-export/zip/preflight`:
    - Authorize task reader.
    - Query clips and `clip_social_content` from `CampaignRepository`.
    - Check for active concurrent downloads via `ArchiveSlot`.
    - Return `{"filename": str, "clip_count": int, "total_bytes": int, "has_campaign_content": bool}`.
  - `GET /tasks/{task_id}/campaign-export/zip`:
    - Authorize task reader.
    - Acquire `ArchiveSlot(user_id)`.
    - Stream dynamic campaign archive on the fly using `StreamingResponse` and `stream_with_slot`.
    - Capture export event: `capture_clip_export(..., surface="campaign_zip", format="zip", ...)`.

### Frontend Requirements:
- [x] **Archive Client Helpers (`frontend/src/lib/clip-archive.ts`)**:
  - Added `campaignArchivePath(taskApiUrl: string, taskId: string): string`.
  - Added `downloadCampaignArchive(...)` calling preflight, checking payload, and triggering download.
  - Added unit tests in `frontend/src/lib/clip-archive.test.ts`.
- [x] **Task Details Page UI (`frontend/src/app/tasks/[id]/page.tsx`)**:
  - Added "Campaign package" button in the task header actions area next to "Download all".
  - Show busy spinner during preflight.
  - Surface informative toast on error / preflight failure.
  - Added unit tests in `frontend/src/app/tasks/[id]/page.test.tsx`.

### Localization & Release Notes:
- [x] Added localized messages in `frontend/messages/*/task.json` (`downloadCampaignPackage`, `downloadCampaignPackageHint`, `errors.downloadCampaignPackage`) across en, de, es, id, pt, zh.
- [x] Added release note in `CHANGELOG.md` under `## 2026-11-16`.
- [x] Verified with `vitest run src/lib/changelog.test.ts`.

---

## 3. Architecture & Technical Design

### Archive Structure
```
morning-routine-campaign-package.zip
├── README.txt
├── campaign-overview.json
├── 01-why-sleep-matters/
│   ├── 01-why-sleep-matters.mp4
│   ├── captions.txt
│   ├── youtube.txt
│   ├── tiktok.txt
│   ├── instagram.txt
│   ├── x.txt
│   ├── metadata.json
│   └── transcript.txt
└── 02-clip-morning-coffee/
    ├── 02-clip-morning-coffee.mp4
    ├── captions.txt
    ...
```

### Memory & Concurrency Efficiency
- Videos are read chunk-by-chunk from disk or S3 without loading whole videos into memory.
- Captions and JSON metadata are small strings encoded in-memory as `io.BytesIO`.
- `ArchiveSlot` in Redis prevents multiple concurrent heavy archive downloads per user.

---

## 4. Implementation Steps
- [x] **Step 1**: Update `backend/src/clip_archive.py` with `campaign_archive_filename`, `format_clip_captions_text`, `resolve_campaign_export_entries`, and unified opener.
- [x] **Step 2**: Add `GET /tasks/{task_id}/campaign-export/zip/preflight` and `GET /tasks/{task_id}/campaign-export/zip` in `backend/src/api/routes/tasks.py`.
- [x] **Step 3**: Unit tests for backend archive resolution and endpoints in `backend/tests/unit/test_clip_archive.py`.
- [x] **Step 4**: Frontend library updates in `frontend/src/lib/clip-archive.ts` and `frontend/src/lib/clip-archive.test.ts`.
- [x] **Step 5**: Frontend UI updates in `frontend/src/app/tasks/[id]/page.tsx` and unit tests in `page.test.tsx`.
- [x] **Step 6**: Localized strings in `frontend/messages/*/task.json`.
- [x] **Step 7**: Changelog entry in `CHANGELOG.md` and verification.

---

## 5. Verification & Testing
- [x] Backend syntax & compilation: `python3 -m py_compile backend/src/clip_archive.py backend/src/api/routes/tasks.py backend/tests/unit/test_clip_archive.py` passed with 0 errors.
- [x] Frontend vitest: `clip-archive.test.ts`, `page.test.tsx`, `changelog.test.ts`, `campaigns.test.ts` (34/34 tests passing).
- [x] Type & lint check: `tsc --noEmit` and `eslint` clean.
