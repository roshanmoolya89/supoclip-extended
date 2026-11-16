# Generate More Clips on Demand Implementation Plan

## Goal
Allow creators to request additional clips from an already-processed video task on demand. The AI analyzes the video transcript alongside all existing clips to determine if more high-quality standalone clips can be extracted. If viable segments exist, it renders the new clips and appends them to the task; if the content is already saturated (e.g. short videos where all key moments have been clipped), the AI explains why no further clips can be generated.

---

## Architecture & Workflow

```mermaid
flowchart TD
    UserClick["User clicks 'Generate more clips'"] --> API["POST /api/tasks/{id}/generate-more-clips"]
    API --> CheckExisting["Load task source, transcript & existing clips"]
    CheckExisting --> AIAnalysis["AI Evaluation: evaluate_additional_clips()"]
    AIAnalysis --> Decision{"Can generate more clips?"}
    Decision -- "No" --> ReturnExplanation["Return can_generate: false + AI explanation"]
    ReturnExplanation --> FrontendDialog["Show friendly explanation dialog in UI"]
    Decision -- "Yes" --> RenderClips["Render new clip(s) using task styling & media storage"]
    RenderClips --> SaveClips["Save to generated_clips & update task.generated_clips_ids"]
    SaveClips --> SocialCopy["Generate social captions for new clip(s)"]
    SocialCopy --> ReturnSuccess["Return can_generate: true + new clips"]
    ReturnSuccess --> FrontendRefresh["Update clip wall & show success toast"]
```

---

## Proposed Changes

### 1. Backend AI Analysis (`backend/src/ai.py` & `backend/src/services/video_service.py`)
- Define structured Pydantic model:
  ```python
  class AdditionalClipsEvaluation(BaseModel):
      can_generate: bool
      reason: str
      segments: List[TranscriptSegment] = []
  ```
- Implement `evaluate_additional_clips(transcript, existing_clips, source_duration, instructions=None, clip_length="auto")`:
  - Evaluates transcript against already covered time ranges and topics.
  - Returns `can_generate: false` with detailed rationale when source duration or content density doesn't support additional standalone clips.
  - Returns new `segments` when distinct opportunities are found.

### 2. Backend Task Service & Endpoint (`backend/src/services/task_service.py` & `backend/src/api/routes/tasks.py`)
- Implement `task_service.generate_more_clips(task_id, user_id, instructions=None)`:
  - Resolves source video path from `upload://` or media cache/storage.
  - Loads transcript from cache/checkpoints.
  - Calls `evaluate_additional_clips`.
  - If `can_generate` is False, returns `{"can_generate": False, "reason": reason, "clips": []}`.
  - If True, renders each new clip using `create_single_clip`, commits to DB, updates `tasks.generated_clips_ids`, and triggers social captions.
- Expose `POST /api/tasks/{task_id}/generate-more-clips` route in `backend/src/api/routes/tasks.py`.

### 3. Frontend UI (`frontend/src/app/tasks/[id]/page.tsx` & components)
- Add **"Generate more clips"** button to the task page header / action bar.
- Add `GenerateMoreClipsDialog`:
  - Shows an optional prompt field (*"Looking for something specific? (optional)"*).
  - Button *"Check & generate clips"*.
  - When AI returns `can_generate: false`: Displays an alert with the AI's explanation (*"No additional clips could be generated from this video..."*).
  - When AI returns `can_generate: true`: Displays toast *"Added X new clip(s)"* and automatically reloads clips.

### 4. Localization (`frontend/messages/*/task.json`)
- Add keys for `generateMoreClips`, `generateMorePromptPlaceholder`, `noMoreClipsTitle`, `noMoreClipsBody`, `generatedMoreSuccess` across `en`, `de`, `es`, `id`, `pt`, and `zh`.

---

## Verification Plan
1. Unit tests in backend for `evaluate_additional_clips` (testing both positive and negative cases).
2. Endpoint tests for `POST /api/tasks/{task_id}/generate-more-clips`.
3. Frontend vitest tests for the dialog and task action.
4. Test with a sample task.
