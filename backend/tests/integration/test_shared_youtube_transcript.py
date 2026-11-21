import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.api.routes import tasks
from src.clip_source_map import load_clip_source_ranges, save_clip_source_ranges
from src.repositories.clip_repository import ClipRepository
from src.repositories.edit_transaction import TaskCancelled
from src.repositories.task_batch_repository import dispatch_batch_parts, get_batch_source, read_transcript_windows
from src.services import shared_youtube_transcript as shared
from src.services.task_service import TaskService
from src.services.video_service import VideoService
from src.source_parts import SourcePart
from src.workflows.contracts import highlights_spec
from src.youtube_source import build_time_map, save_time_map
from tests.fixtures.factories import create_user
from tests.integration.test_upload_idempotency import _headers_for

URL = "https://www.youtube.com/watch?v=AbCdEfG1234"


@pytest.fixture
async def recording(client, app, db_session, monkeypatch, tmp_path):
    user_id = str(uuid4())
    await create_user(db_session, user_id=user_id)
    headers = {**_headers_for(user_id), "Idempotency-Key": "shared-highlights-test"}
    config = app.state.config
    monkeypatch.setattr(config, "youtube_shared_batch_transcript", True)
    monkeypatch.setattr(config, "max_source_part_duration_seconds", 3600)
    monkeypatch.setattr(config, "temp_dir", str(tmp_path))
    monkeypatch.setattr(config, "transcription_provider", "assemblyai")
    monkeypatch.setattr(config, "media_storage", "local")
    monkeypatch.setattr(tasks, "_preflight_youtube_source", AsyncMock(return_value={"duration": 3620}))
    queue = app.state.queue_adapter
    before = len(queue.enqueued_jobs)
    body = {"source": {"url": URL}, "source_processing": {"mode": "split_full_source", "part_size_seconds": 3600}}
    response = await client.post("/tasks/", json=body, headers=headers)
    assert response.status_code == 200, response.text
    batch = response.json()
    assert batch["is_planning"] is True
    assert [job["args"][0] for job in queue.enqueued_jobs[before:]] == [batch["parts"][0]["task_id"]]
    assert (await client.post("/tasks/", json=body, headers=headers)).json()["batch_id"] == batch["batch_id"]
    return batch, queue, user_id, headers


async def test_batch_resumes_paid_windows_and_renders_cross_boundary_clip_once(
    client, recording, db_session, monkeypatch, tmp_path,
):
    batch, queue, user_id, headers = recording
    batch_id = batch["batch_id"]
    first, second = [part["task_id"] for part in batch["parts"]]
    service = TaskService(db_session)
    service._send_completion_notification_if_needed = AsyncMock()
    attempted = []

    async def audio(_url, window, _task, scratch, *_args):
        attempted.append(window)
        if len(attempted) == 2:
            raise RuntimeError("temporary interruption")
        path = scratch / f"{window.start}.flac"
        path.touch()
        return path

    async def transcribe(media, **_kwargs):
        window_start = int(media.stem)
        words = {0: [(1000, "Opening")], 1797: [(3596_000, "Setup")], 3597: [(3604_000, "Payoff")]}
        payload = {"words": [
            {"start": start - window_start * 1000, "end": start + 500 - window_start * 1000, "text": word}
            for start, word in words[window_start]
        ], "language_code": "en"}
        media.with_suffix(".transcript_cache.json").write_text(json.dumps(payload))
        return "Recognized speech"

    async def analyze(transcript, **_kwargs):
        assert "Setup" in transcript and "Payoff" in transcript
        return SimpleNamespace(summary="Demo", key_topics=[], most_relevant_segments=[
            {"start_time": "59:55", "end_time": "60:15", "text": "Setup Payoff", "relevance_score": .9},
        ])

    async def materialize(_service, _batch, _url, _task, workspace, _quality, segments, *_args):
        assert [(clip["start_time"], clip["end_time"]) for clip in segments] == [("59:55", "60:15")]
        path = workspace / "cross-boundary.mp4"
        path.touch()
        save_time_map(path, build_time_map([(3595, 3615)]))
        return path

    async def render(path, segment, *_args, **_kwargs):
        assert (segment["start_time"], segment["end_time"]) == ("00:00", "00:20")
        words = json.loads(path.with_suffix(".transcript_cache.json").read_text())["words"]
        assert [(word["text"], word["start"]) for word in words] == [("Setup", 1000), ("Payoff", 9000)]
        clip = tmp_path / "clip.mp4"
        clip.touch()
        save_clip_source_ranges(clip, [(0, 20)], [0])
        return {"filename": clip.name, "path": str(clip), "start_time": "00:00", "end_time": "00:20", "duration": 20}

    monkeypatch.setattr(shared, "materialize_youtube_part_audio", audio)
    monkeypatch.setattr(shared, "materialize_source_part", AsyncMock(side_effect=RuntimeError("temporary interruption")))
    monkeypatch.setattr(shared, "materialize_shared_youtube_highlights", AsyncMock(side_effect=materialize))
    service.video_service.generate_transcript = AsyncMock(side_effect=transcribe)
    model = AsyncMock(side_effect=analyze)
    monkeypatch.setattr(VideoService, "analyze_transcript", model)
    service.video_service.prepare_source = AsyncMock(side_effect=lambda path: path)
    service.video_service._drop_static_segments = lambda _, clips: clips
    service.video_service.create_single_clip = AsyncMock(side_effect=render)

    with pytest.raises(RuntimeError, match="temporary interruption"):
        await service.process_task(first, URL, "youtube", user_id=user_id)
    assert list(await read_transcript_windows(db_session, batch_id, start=0, end=3620)) == [0]
    assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 0
    recovery = await client.post(f"/tasks/batches/{batch_id}/retry", headers=headers, json={"task_id": first})
    assert recovery.status_code == 200, recovery.text

    assert (await service.process_task(first, URL, "youtube", user_id=user_id))["clips_count"] == 0
    assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 1
    assert queue.enqueued_jobs[-1]["args"][0] == second
    assert (await service.process_task(second, URL, "youtube", user_id=user_id))["clips_count"] == 1
    assert attempted.count(SourcePart(0, 1803)) == 1
    assert service.video_service.generate_transcript.await_count == 3
    model.assert_awaited_once()
    service.video_service.create_single_clip.assert_awaited_once()
    saved, = await ClipRepository.get_clips_by_task(db_session, second)
    assert (saved["start_time"], saved["end_time"]) == ("59:55", "60:15")
    assert load_clip_source_ranges(Path(saved["file_path"])) == [(3595, 3615)]
    status = (await client.get(f"/tasks/batches/{batch_id}", headers=headers)).json()
    assert status["status"] == "completed"
    assert status["is_planning"] is False


async def test_cancelling_batch_prevents_sibling_dispatch_or_late_checkpoints(client, recording, db_session):
    batch, queue, _, headers = recording
    batch_id = batch["batch_id"]
    cancelled = await client.post(f"/tasks/batches/{batch_id}/cancel", headers=headers)
    assert cancelled.json()["status"] == "cancelled"
    assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 0
    with pytest.raises(TaskCancelled):
        await shared.save_transcript_window(db_session, batch_id, SourcePart(0, 10), "key", {"words": []})
    await db_session.rollback()
    assert (await get_batch_source(db_session, batch_id))["highlight_plan"] == {}


async def test_configured_youtube_captions_are_reused_without_audio_transcription(
    app, recording, db_session, monkeypatch, tmp_path,
):
    batch, _, _, _ = recording
    batch_id = batch["batch_id"]
    config = app.state.config
    monkeypatch.setattr(config, "transcription_provider", "youtube_captions")
    captions = "[59:56 - 60:04] Setup and payoff across the boundary"
    reads = []

    def read(_url, **kwargs):
        reads.append(kwargs["source_range"])
        return captions

    monkeypatch.setattr(shared, "transcribe_with_youtube_captions", read)
    service = SimpleNamespace(
        generate_transcript=AsyncMock(side_effect=AssertionError("Paid transcription should not run")),
        _select_highlight_segments=AsyncMock(return_value=(SimpleNamespace(summary="", key_topics=[]), [], 1, False)),
    )
    context = dict(url=URL, task_id=batch["parts"][0]["task_id"], processing_mode="fast",
                   spec=highlights_spec(), config=config, quality=None, performance_context=None,
                   input_key="test-captions", should_cancel=None, progress=AsyncMock(), workspace=tmp_path)
    source = await get_batch_source(db_session, batch_id)
    first = await shared.prepare_shared_highlights(db_session, service, source, **context)
    again = await shared.prepare_shared_highlights(db_session, service, source, **context)
    assert first == again
    assert reads == [(0, 3620)]
    assert service._select_highlight_segments.await_args.kwargs["transcript"] == captions
    service.generate_transcript.assert_not_awaited()
