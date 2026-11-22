import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import httpx
from sqlalchemy import text

from src.api.routes import tasks
from src.ai import TRANSCRIPT_ANALYSIS_CACHE_VERSION, split_transcript_into_windows
from src.clip_source_map import load_clip_source_ranges, save_clip_source_ranges
from src.repositories.clip_repository import ClipRepository
from src.repositories.edit_transaction import TaskCancelled
from src.repositories.task_batch_repository import dispatch_batch_parts, get_batch_source, read_transcript_windows, save_batch_highlights
from src.repositories.task_checkpoint_repository import checkpoint_input_key
from src.repositories.task_repository import TaskRepository
from src.services import (
    anthropic_highlight_batch,
    gemini_highlight_batch,
    ollama_highlight_batch,
    openai_highlight_batch,
    openrouter_highlight_batch,
)
from src.services import shared_youtube_transcript as shared
from src.services.task_service import TaskService
from src.services.video_service import VideoService
from src.source_parts import SourcePart
from src.workflows.contracts import highlights_spec
from src.youtube_rate_limit import WAITING_MESSAGE, YouTubeRateLimited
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


async def test_saved_highlights_wait_for_youtube_then_resume(client, recording, db_session, monkeypatch):
    batch, queue, user_id, headers = recording
    batch_id = batch["batch_id"]
    first, second = [part["task_id"] for part in batch["parts"]]
    segments = [{"start_time": "01:00", "end_time": "01:20"}]
    await save_batch_highlights(db_session, batch_id, {
        "segments": segments, "input_key": "saved-transcript", "summary": "", "key_topics": [],
    })
    await TaskRepository.update_task_status(db_session, second, "completed")
    delays = [
        YouTubeRateLimited(90, upstream=True),
        YouTubeRateLimited(30, upstream=False),
        YouTubeRateLimited(60, upstream=True),
    ]

    async def render(_db, _service, _batch, plan, _part, *, progress, **_kwargs):
        assert plan["segments"] == segments
        await progress(65, "Downloading selected segments...")
        if delays:
            raise delays.pop(0)
        return {"segments_to_render": []}

    monkeypatch.setattr("src.services.task_service.render_shared_part", render)
    service = TaskService(db_session)
    for attempts, minimum_delay in [(1, 90), (1, 30), (2, 120)]:
        result = await service.process_task(first, URL, "youtube", user_id=user_id)
        assert result["download_pending"] is True
        part = (await client.get(f"/tasks/batches/{batch_id}", headers=headers)).json()["parts"][0]
        assert (part["status"], part["progress"], part["progress_message"]) == ("queued", 65, WAITING_MESSAGE)
        assert part["youtube_retry_at"]
        assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 0

        row = (await db_session.execute(text("""
            SELECT (source_metadata->>'youtube_retry_attempts')::integer AS attempts,
                   EXTRACT(EPOCH FROM (source_metadata->>'youtube_retry_at')::timestamptz - now()) AS seconds
            FROM tasks WHERE id = :id
        """), {"id": first})).one()
        assert row.attempts == attempts
        assert minimum_delay - 5 <= row.seconds <= minimum_delay

        await db_session.execute(text("""
            UPDATE tasks SET source_metadata = source_metadata || jsonb_build_object('youtube_retry_at', now())
            WHERE id = :id
        """), {"id": first})
        await db_session.commit()
        assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 1

    await service.process_task(first, URL, "youtube", user_id=user_id)
    part = (await client.get(f"/tasks/batches/{batch_id}", headers=headers)).json()["parts"][0]
    assert part["status"] == "completed"
    assert part["youtube_retry_at"] is None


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


async def test_retry_generation_uses_saved_windows_and_schedules_gemini_poll(
    app, client, recording, db_session, monkeypatch,
):
    batch, queue, user_id, headers = recording
    batch_id = batch["batch_id"]
    first, second = [part["task_id"] for part in batch["parts"]]
    config = app.state.config
    monkeypatch.setattr(config, "youtube_gemini_batch_analysis", True)
    monkeypatch.setattr(config, "transcription_provider", "youtube_captions")
    monkeypatch.setattr(config, "llm", "google-gla:gemini-3-flash-preview")
    monkeypatch.setattr(config, "rerank_llm", config.llm)
    monkeypatch.setattr(config, "google_api_key", "test-only-key")
    payoff = ("I saved three thousand dollars by repairing the old machine. The vendor quoted a replacement, "
              "but we traced the fault to a loose cable and fixed it before the morning shift started.")
    transcript = f"[00:01 - 00:15] Opening\n[16:00 - 16:20] A mid-video story\n[59:55 - 60:15] {payoff}"
    window_ids = [str(i) for i, _ in enumerate(split_transcript_into_windows(transcript))]
    assert len(window_ids) >= 3
    input_key = checkpoint_input_key(URL, "youtube", "fast", "auto", config)
    input_key += f":v1:{config.assembly_ai_speech_model}:{config.fast_mode_transcript_model}"
    window_key = f"{TRANSCRIPT_ANALYSIS_CACHE_VERSION}:{input_key}:{config.llm}:{config.rerank_llm}"
    empty = {"most_relevant_segments": [], "summary": "Demo", "key_topics": []}
    await shared.save_transcript_window(db_session, batch_id, SourcePart(0, 3620), input_key, {"text": transcript})
    await save_batch_highlights(db_session, batch_id, {"analysis_windows": {"0": empty}, "window_key": window_key})
    await TaskRepository.update_task_status(db_session, first, "error")
    monkeypatch.setattr(shared, "transcribe_with_youtube_captions", lambda *_args, **_kwargs: pytest.fail("saved transcript should be reused"))
    monkeypatch.setattr(shared, "materialize_shared_youtube_highlights", AsyncMock(side_effect=AssertionError("only the second part owns the clip")))
    monkeypatch.setattr("src.ai.get_transcript_agent", lambda *_: pytest.fail("interactive analysis should not run"))
    monkeypatch.setattr("src.ai.rerank_candidates", AsyncMock(side_effect=lambda segments, *_args, **_kwargs: segments))

    calls = []
    submitted_keys = []
    finished = False

    def provider(request):
        calls.append((request.method, request.url.path))
        assert request.headers["x-goog-api-key"] == "test-only-key"
        if request.url.path == "/v1beta/models/gemini-3-flash-preview":
            return httpx.Response(200, json={"outputTokenLimit": 4096})
        if request.method == "POST":
            assert request.url.path == "/v1beta/models/gemini-3-flash-preview:batchGenerateContent"
            submitted = json.loads(request.content)["batch"]["inputConfig"]["requests"]["requests"]
            submitted_keys.extend(item["metadata"]["key"] for item in submitted)
            assert all(item["request"]["generationConfig"]["responseMimeType"] == "application/json" for item in submitted)
            assert all(item["request"]["generationConfig"]["responseSchema"]["type"] == "OBJECT" for item in submitted)
            assert all(item["request"]["generationConfig"]["maxOutputTokens"] == 4096 for item in submitted)
            return httpx.Response(200, json={"name": "batches/resume-demo"})
        assert request.url.path == "/v1beta/batches/resume-demo"
        if not finished:
            return httpx.Response(200, json={"metadata": {"state": "JOB_STATE_RUNNING"}})
        outputs = []
        for key in submitted_keys:
            data = {**empty}
            if key == submitted_keys[-1]:
                data["most_relevant_segments"] = [{"start_time": "59:55", "end_time": "60:15", "text": payoff,
                                                   "relevance_score": 0.9, "reasoning": "Standalone closing moment"}]
            outputs.append({"metadata": {"key": key}, "response": {"candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": json.dumps(data)}],
            }}]}})
        return httpx.Response(200, json={"done": True, "metadata": {"state": "BATCH_STATE_SUCCEEDED"},
                                         "response": {"inlinedResponses": {"inlinedResponses": outputs}}})

    monkeypatch.setattr(gemini_highlight_batch, "gemini_http_client", lambda *_args, **_kwargs: httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/v1beta/", headers={"x-goog-api-key": "test-only-key"},
        transport=httpx.MockTransport(provider),
    ))
    retry = await client.post(f"/tasks/batches/{batch_id}/retry", headers=headers, json={"task_id": first})
    assert retry.status_code == 200, retry.text
    waiting = await TaskService(db_session).process_task(first, URL, "youtube", user_id=user_id)
    assert waiting["analysis_pending"] is True
    assert submitted_keys == window_ids[1:]
    status = (await client.get(f"/tasks/batches/{batch_id}", headers=headers)).json()
    assert status["waiting_for_gemini"] is True
    assert status["waiting_for_batch"] is True
    assert status["parts"][0]["progress"] == 50

    async def dispatch_poll():
        assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 0
        await db_session.execute(text("""
            UPDATE task_batches SET highlight_plan = highlight_plan || jsonb_build_object('ai_batch_poll_at', now())
            WHERE id = :id
        """), {"id": batch_id})
        await db_session.commit()
        assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 1
        assert queue.enqueued_jobs[-1]["args"][0] == first

    await dispatch_poll()
    assert (await TaskService(db_session).process_task(first, URL, "youtube", user_id=user_id))["analysis_pending"]
    finished = True
    await dispatch_poll()
    result = await TaskService(db_session).process_task(first, URL, "youtube", user_id=user_id)
    assert result["clips_count"] == 0
    plan = (await get_batch_source(db_session, batch_id))["highlight_plan"]
    assert plan["segments"][0]["end_time"] == "60:15"
    assert calls == [
        ("GET", "/v1beta/models/gemini-3-flash-preview"),
        ("POST", "/v1beta/models/gemini-3-flash-preview:batchGenerateContent"),
        ("GET", "/v1beta/batches/resume-demo"),
        ("GET", "/v1beta/batches/resume-demo"),
    ]
    assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 1
    assert queue.enqueued_jobs[-1]["args"][0] == second


@pytest.mark.parametrize(("provider", "llm_name"), [
    ("openai", "openai:gpt-5-mini"),
    ("anthropic", "anthropic:claude-sonnet-5-5"),
    ("openrouter", "openrouter:anthropic/claude-sonnet-5.5"),
    ("ollama", "ollama:qwen3.8:27b"),
])
async def test_retry_generation_reuses_saved_windows_for_every_provider_adapter(
    app, client, recording, db_session, monkeypatch, provider, llm_name,
):
    batch, queue, user_id, headers = recording
    batch_id = batch["batch_id"]
    first, second = [part["task_id"] for part in batch["parts"]]
    config = app.state.config
    monkeypatch.setattr(config, "ai_batch_provider", provider)
    monkeypatch.setattr(config, "youtube_gemini_batch_analysis", False)
    monkeypatch.setattr(config, "transcription_provider", "youtube_captions")
    monkeypatch.setattr(config, "llm", llm_name)
    monkeypatch.setattr(config, "rerank_llm", llm_name)
    monkeypatch.setattr(config, "openai_api_key", "test-openai-key")
    monkeypatch.setattr(config, "anthropic_api_key", "test-anthropic-key")
    monkeypatch.setattr(config, "openrouter_api_key", "test-openrouter-key")

    payoff = ("I saved three thousand dollars by repairing the old machine. The vendor quoted a replacement, "
              "but we traced the fault to a loose cable and fixed it before the morning shift started.")
    transcript = (
        "[00:01 - 00:15] Opening\n"
        "[16:00 - 16:20] A mid-video story\n"
        "[32:00 - 32:20] Another mid-video point\n"
        f"[59:55 - 60:15] {payoff}"
    )
    window_ids = [str(i) for i, _ in enumerate(split_transcript_into_windows(transcript))]
    assert len(window_ids) >= 4
    input_key = checkpoint_input_key(URL, "youtube", "fast", "auto", config)
    input_key += f":v1:{config.assembly_ai_speech_model}:{config.fast_mode_transcript_model}"
    window_key = f"{TRANSCRIPT_ANALYSIS_CACHE_VERSION}:{input_key}:{config.llm}:{config.rerank_llm}"
    empty = {"most_relevant_segments": [], "summary": "Demo", "key_topics": []}
    closing = {
        "most_relevant_segments": [{
            "start_time": "59:55", "end_time": "60:15", "text": payoff,
            "relevance_score": 0.9, "reasoning": "Standalone closing moment",
        }],
        "summary": "Demo", "key_topics": ["repair"],
    }
    await shared.save_transcript_window(db_session, batch_id, SourcePart(0, 3620), input_key, {"text": transcript})
    await save_batch_highlights(db_session, batch_id, {"analysis_windows": {"0": empty}, "window_key": window_key})
    await TaskRepository.update_task_status(db_session, first, "error")
    monkeypatch.setattr(shared, "transcribe_with_youtube_captions", lambda *_a, **_k: pytest.fail("saved transcript should be reused"))
    monkeypatch.setattr(shared, "materialize_shared_youtube_highlights", AsyncMock(side_effect=AssertionError("only the second part owns the clip")))
    monkeypatch.setattr("src.ai.get_transcript_agent", lambda *_: pytest.fail("interactive analysis should not run"))
    rerank = AsyncMock(side_effect=lambda segments, *_args, **_kwargs: segments)
    monkeypatch.setattr("src.ai.rerank_candidates", rerank)

    submitted_keys: list[str] = []
    real_async_client = httpx.AsyncClient
    expected_missing = window_ids[1:]

    if provider == "openai":
        files: dict[str, bytes] = {}

        class FakeFiles:
            async def create(self, **kwargs):
                files["in"] = kwargs["file"][1]
                return SimpleNamespace(id="file-in")

            async def content(self, file_id):
                return SimpleNamespace(content=files[file_id])

        class FakeBatches:
            async def create(self, **kwargs):
                rows = [json.loads(line) for line in files["in"].decode().splitlines() if line]
                submitted_keys.extend(row["custom_id"] for row in rows)
                out_lines = []
                for key in submitted_keys:
                    payload = closing if key == expected_missing[-1] else empty
                    out_lines.append(json.dumps({
                        "custom_id": key,
                        "response": {"status_code": 200, "body": {"status": "completed", "output_text": json.dumps(payload)}},
                    }))
                files["out"] = ("\n".join(out_lines) + "\n").encode()
                return SimpleNamespace(id="batch-openai-demo")

            async def retrieve(self, batch_id):
                return SimpleNamespace(id=batch_id, status="completed", output_file_id="out", error_file_id=None)

        class FakeClient:
            def __init__(self, **kwargs):
                self.files = FakeFiles()
                self.batches = FakeBatches()

            async def close(self):
                pass

        monkeypatch.setattr(openai_highlight_batch, "AsyncOpenAI", FakeClient)

    elif provider == "anthropic":
        custom_ids: list[str] = []

        class FakeBatches:
            async def create(self, *, requests):
                custom_ids.extend(item["custom_id"] for item in requests)
                submitted_keys.extend(expected_missing[:len(requests)])
                return SimpleNamespace(id="batch-anthropic-demo")

            async def retrieve(self, batch_id):
                return SimpleNamespace(id=batch_id, processing_status="ended")

            async def results(self, batch_id):
                async def stream():
                    for idx, cid in enumerate(custom_ids):
                        payload = closing if idx == len(custom_ids) - 1 else empty
                        yield SimpleNamespace(
                            custom_id=cid,
                            result=SimpleNamespace(
                                type="succeeded",
                                message=SimpleNamespace(
                                    stop_reason="end_turn",
                                    content=[SimpleNamespace(type="text", text=json.dumps(payload))],
                                ),
                            ),
                        )
                return stream()

        class FakeClient:
            def __init__(self, **kwargs):
                self.messages = SimpleNamespace(batches=FakeBatches())

            async def close(self):
                pass

        monkeypatch.setattr(anthropic_highlight_batch.anthropic, "AsyncAnthropic", FakeClient)

    elif provider == "openrouter":
        custom_ids = []

        def or_handler(request):
            if request.url.path.endswith("/endpoints"):
                return httpx.Response(200, json={"data": {"endpoints": [{
                    "supported_parameters": ["structured_outputs"], "max_completion_tokens": 8192,
                }]}})
            if request.method == "POST":
                reqs = json.loads(request.content)["requests"]
                custom_ids.extend(item["custom_id"] for item in reqs)
                submitted_keys.extend(expected_missing[:len(reqs)])
                return httpx.Response(202, json={"id": "batch-or-demo", "status": "validating"})
            results = []
            for idx, cid in enumerate(custom_ids):
                payload = closing if idx == len(custom_ids) - 1 else empty
                results.append({"custom_id": cid, "response": {"status_code": 200, "body": {
                    "status": "completed", "output_text": json.dumps(payload),
                }}})
            return httpx.Response(200, json={"id": "batch-or-demo", "status": "completed", "results": results})

        monkeypatch.setattr(openrouter_highlight_batch.httpx, "AsyncClient", lambda **kwargs: real_async_client(
            base_url=kwargs["base_url"], transport=httpx.MockTransport(or_handler),
        ))

    elif provider == "ollama":
        def ollama_handler(request):
            prompt = json.loads(request.content)["prompt"]
            is_closing = "59:55" in prompt
            submitted_keys.append(expected_missing[-1] if is_closing else expected_missing[len(submitted_keys)])
            payload = closing if is_closing else empty
            return httpx.Response(200, json={"done": True, "done_reason": "stop", "response": json.dumps(payload)})

        monkeypatch.setattr(ollama_highlight_batch.httpx, "AsyncClient", lambda **kwargs: real_async_client(
            base_url=kwargs["base_url"], transport=httpx.MockTransport(ollama_handler),
        ))

    retry = await client.post(f"/tasks/batches/{batch_id}/retry", headers=headers, json={"task_id": first})
    assert retry.status_code == 200, retry.text

    waiting = await TaskService(db_session).process_task(first, URL, "youtube", user_id=user_id)
    assert waiting["analysis_pending"] is True
    status = (await client.get(f"/tasks/batches/{batch_id}", headers=headers)).json()
    assert status["waiting_for_batch"] is True
    assert status["parts"][0]["progress"] == 50

    # Drive polling / local queue ticks until planning finishes and renders part 1 (0 owned clips).
    result = waiting
    for _ in range(5):
        if not result.get("analysis_pending"):
            break
        assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 0
        await db_session.execute(text("""
            UPDATE task_batches SET highlight_plan = highlight_plan || jsonb_build_object('ai_batch_poll_at', now())
            WHERE id = :id
        """), {"id": batch_id})
        await db_session.commit()
        assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 1
        assert queue.enqueued_jobs[-1]["args"][0] == first
        result = await TaskService(db_session).process_task(first, URL, "youtube", user_id=user_id)

    assert result["clips_count"] == 0
    assert len(submitted_keys) == len(expected_missing)
    plan = (await get_batch_source(db_session, batch_id))["highlight_plan"]
    assert plan["segments"][0]["end_time"] == "60:15"
    assert await dispatch_batch_parts(db_session, queue, batch_id=batch_id) == 1
    assert queue.enqueued_jobs[-1]["args"][0] == second
