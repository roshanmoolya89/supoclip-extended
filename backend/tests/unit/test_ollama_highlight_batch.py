import json

import httpx
import pytest

from src.services import ollama_highlight_batch as batches


def test_ollama_root_handles_openai_compatible_url():
    assert batches.api_root("http://localhost:11434/v1") == "http://localhost:11434/"


@pytest.mark.asyncio
async def test_ollama_queue_checkpoints_two_windows_then_resumes(monkeypatch):
    plan = {}
    saved = {}
    calls = []
    good = {"most_relevant_segments": [], "summary": "ok", "key_topics": []}

    def provider(request):
        body = json.loads(request.content)
        calls.append(body["prompt"])
        assert request.url.path == "/api/generate"
        assert body["stream"] is False
        return httpx.Response(200, json={"done": True, "done_reason": "stop", "response": json.dumps(good)})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(batches.httpx, "AsyncClient", lambda **kwargs: real_client(
        base_url=kwargs["base_url"], transport=httpx.MockTransport(provider),
    ))

    async def persist(patch):
        plan.update(patch)

    options = dict(base_url="http://localhost:11434/v1", model="synthetic-model",
                   batch_id="demo", window_key="same", clip_length="auto",
                   saved_windows=saved, persist=persist)
    with pytest.raises(batches.OllamaBatchPending):
        await batches.advance_ollama_highlights(plan, prompts={"one": "A", "two": "B", "three": "C"}, **options)
    assert calls == ["A", "B"]
    assert len(plan["analysis_windows"]) == 2
    await batches.advance_ollama_highlights(plan, **options)
    assert calls == ["A", "B", "C"]
    assert saved == {key: good for key in ("one", "two", "three")}
    assert plan["ai_batch"] is None
