"""Phase 4 verification matrix across all five AI batch adapters.

Exercises full success, mixed success + missing-only retry, malformed/truncated/refused
outputs, cancellation, resume after restart, ambiguous submission recovery, and
exception propagation through ``ai.get_most_relevant_parts_by_transcript``.
"""

from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from src import ai
from src.ai_batch import (
    BatchError,
    BatchPending,
    advance_highlight_batch,
    cancel_highlight_batch,
)
from src.services import (
    anthropic_highlight_batch,
    gemini_highlight_batch,
    ollama_highlight_batch,
    openai_highlight_batch,
    openrouter_highlight_batch,
)

PROVIDERS = ("google", "openai", "anthropic", "openrouter", "ollama")
_REAL_ASYNC_CLIENT = httpx.AsyncClient

GOOD_ANALYSIS = {
    "most_relevant_segments": [],
    "summary": "Complete window analysis",
    "key_topics": ["testing"],
}
GOOD_JSON = json.dumps(GOOD_ANALYSIS)


def _config(provider: str):
    models = {
        "google": "google-gla:gemini-3-flash-preview",
        "openai": "openai:gpt-5-mini",
        "anthropic": "anthropic:claude-sonnet-5-5",
        "openrouter": "openrouter:anthropic/claude-sonnet-5.5",
        "ollama": "ollama:qwen3.8:27b",
    }
    return SimpleNamespace(
        llm=models[provider],
        ai_batch_provider=provider,
        youtube_gemini_batch_analysis=False,
        google_api_key="synthetic-google-key",
        openai_api_key="synthetic-openai-key",
        anthropic_api_key="synthetic-anthropic-key",
        openrouter_api_key="synthetic-openrouter-key",
        resolve_ollama_base_url=lambda: "http://127.0.0.1:11434/v1",
    )


def _install_fake_provider(
    monkeypatch,
    provider: str,
    *,
    outcomes: dict[str, str],
    lose_create_reply: bool = False,
    still_running_once: bool = False,
):
    """Install a hermetic fake transport for ``provider`` returning scripted per-window outcomes.

    Supported outcome tokens:
    - ``"ok"``: valid TranscriptAnalysis JSON
    - ``"error"``: provider-side per-item error
    - ``"malformed"``: broken JSON text
    - ``"truncated"``: output-limit stop reason
    - ``"refusal"``: safety/refusal stop reason
    """
    state = {"creates": 0, "cancels": [], "polls": 0, "batches": {}, "pending_once": still_running_once}
    real_async_client = _REAL_ASYNC_CLIENT

    if provider == "google":
        def handler(request: httpx.Request):
            if request.url.path == "/v1beta/models/gemini-3-flash-preview":
                return httpx.Response(200, json={"outputTokenLimit": 65536})
            if request.method == "POST" and request.url.path.endswith(":batchGenerateContent"):
                state["creates"] += 1
                body = json.loads(request.content)["batch"]
                name = f"batches/google-{state['creates']}"
                keys = [item["metadata"]["key"] for item in body["inputConfig"]["requests"]["requests"]]
                state["batches"][name] = {"display_name": body["displayName"], "keys": keys}
                if lose_create_reply and state["creates"] == 1:
                    raise httpx.ReadTimeout("lost reply")
                return httpx.Response(200, json={"name": name})
            if request.method == "POST" and request.url.path.endswith(":cancel"):
                state["cancels"].append(request.url.path.removeprefix("/v1beta/").removesuffix(":cancel"))
                return httpx.Response(204)
            if request.method == "GET" and request.url.path == "/v1beta/batches":
                ops = [
                    _google_operation(name, info["display_name"], info["keys"], outcomes)
                    for name, info in state["batches"].items()
                ]
                return httpx.Response(200, json={"operations": ops})
            name = request.url.path.removeprefix("/v1beta/")
            state["polls"] += 1
            info = state["batches"].get(name) or {"display_name": "restored", "keys": list(outcomes)}
            if state["pending_once"]:
                state["pending_once"] = False
                return httpx.Response(200, json={"name": name, "metadata": {"state": "JOB_STATE_RUNNING"}})
            return httpx.Response(200, json=_google_operation(name, info["display_name"], info["keys"], outcomes))

        monkeypatch.setattr(
            gemini_highlight_batch,
            "gemini_http_client",
            lambda *_args, **_kwargs: real_async_client(
                base_url="https://generativelanguage.googleapis.com/v1beta/",
                transport=httpx.MockTransport(handler),
            ),
        )
        return state

    if provider == "openai":
        files: dict[str, bytes] = {}

        class FakeFiles:
            async def create(self, **kwargs):
                file_id = f"file-in-{len(files) + 1}"
                files[file_id] = kwargs["file"][1]
                return SimpleNamespace(id=file_id)

            async def content(self, file_id):
                return SimpleNamespace(content=files.get(file_id, b""))

        class FakeBatches:
            async def create(self, **kwargs):
                state["creates"] += 1
                batch_id = f"batch-openai-{state['creates']}"
                rows = [json.loads(line) for line in files[kwargs["input_file_id"]].decode().splitlines() if line]
                keys = [row["custom_id"] for row in rows]
                out_id, err_id = f"file-out-{batch_id}", f"file-err-{batch_id}"
                out_bytes, err_bytes = _openai_files(keys, outcomes)
                files[out_id], files[err_id] = out_bytes, err_bytes
                state["batches"][batch_id] = SimpleNamespace(
                    id=batch_id,
                    status="completed",
                    output_file_id=out_id if out_bytes else None,
                    error_file_id=err_id if err_bytes else None,
                    metadata=kwargs.get("metadata") or {},
                )
                if lose_create_reply and state["creates"] == 1:
                    raise TimeoutError("lost reply")
                return SimpleNamespace(id=batch_id)

            async def retrieve(self, batch_id):
                state["polls"] += 1
                if state["pending_once"]:
                    state["pending_once"] = False
                    return SimpleNamespace(id=batch_id, status="in_progress")
                if batch_id not in state["batches"]:
                    out_id, err_id = f"file-out-{batch_id}", f"file-err-{batch_id}"
                    out_bytes, err_bytes = _openai_files(list(outcomes), outcomes)
                    files[out_id], files[err_id] = out_bytes, err_bytes
                    return SimpleNamespace(
                        id=batch_id,
                        status="completed",
                        output_file_id=out_id if out_bytes else None,
                        error_file_id=err_id if err_bytes else None,
                    )
                return state["batches"][batch_id]

            async def list(self, **kwargs):
                return SimpleNamespace(
                    data=list(state["batches"].values()),
                    has_next_page=lambda: False,
                )

            async def cancel(self, batch_id):
                state["cancels"].append(batch_id)

        class FakeClient:
            def __init__(self, **kwargs):
                self.files = FakeFiles()
                self.batches = FakeBatches()

            async def close(self):
                pass

        monkeypatch.setattr(openai_highlight_batch, "AsyncOpenAI", FakeClient)
        return state

    if provider == "anthropic":
        class FakeBatches:
            async def create(self, *, requests):
                state["creates"] += 1
                batch_id = f"batch-anthropic-{state['creates']}"
                custom_ids = [item["custom_id"] for item in requests]
                state["batches"][batch_id] = custom_ids
                if lose_create_reply and state["creates"] == 1:
                    raise TimeoutError("lost reply")
                return SimpleNamespace(id=batch_id)

            async def retrieve(self, batch_id):
                state["polls"] += 1
                if state["pending_once"]:
                    state["pending_once"] = False
                    return SimpleNamespace(id=batch_id, processing_status="in_progress")
                return SimpleNamespace(id=batch_id, processing_status="ended")

            def list(self, **kwargs):
                async def gen():
                    for batch_id in state["batches"]:
                        yield SimpleNamespace(id=batch_id, processing_status="ended")
                return gen()

            async def results(self, batch_id):
                custom_ids = state["batches"].get(batch_id)
                if custom_ids is None:
                    custom_ids = [f"restored_{i}" for i in range(len(outcomes))]
                keys = list(outcomes)

                async def stream():
                    for idx, custom_id in enumerate(custom_ids):
                        outcome = outcomes[keys[idx % len(keys)]]
                        yield _anthropic_result_item(custom_id, outcome)
                return stream()

            async def cancel(self, batch_id):
                state["cancels"].append(batch_id)

        class FakeClient:
            def __init__(self, **kwargs):
                self.messages = SimpleNamespace(batches=FakeBatches())

            async def close(self):
                pass

        monkeypatch.setattr(anthropic_highlight_batch.anthropic, "AsyncAnthropic", FakeClient)
        return state

    if provider == "openrouter":
        def handler(request: httpx.Request):
            if request.url.path.endswith("/endpoints"):
                return httpx.Response(200, json={"data": {"endpoints": [{
                    "supported_parameters": ["structured_outputs"],
                    "max_completion_tokens": 8192,
                    "context_length": 128000,
                }]}})
            if request.method == "POST" and request.url.path == "/api/v1/batches":
                state["creates"] += 1
                payload = json.loads(request.content)
                batch_id = f"batch-openrouter-{state['creates']}"
                custom_ids = [item["custom_id"] for item in payload["requests"]]
                state["batches"][batch_id] = custom_ids
                if lose_create_reply and state["creates"] == 1:
                    raise httpx.ReadTimeout("lost reply")
                return httpx.Response(202, json={"id": batch_id, "status": "validating"})
            if request.method == "GET" and request.url.path == "/api/v1/batches":
                return httpx.Response(200, json={
                    "data": [{"id": bid, "status": "completed"} for bid in state["batches"]],
                    "has_more": False,
                })
            batch_id = request.url.path.removeprefix("/api/v1/batches/")
            state["polls"] += 1
            if state["pending_once"]:
                state["pending_once"] = False
                return httpx.Response(200, json={"id": batch_id, "status": "in_progress"})
            custom_ids = state["batches"].get(batch_id) or [f"restored_{i}" for i in range(len(outcomes))]
            keys = list(outcomes)
            results = [
                _openai_item(custom_id, outcomes[keys[idx % len(keys)]])
                for idx, custom_id in enumerate(custom_ids)
            ]
            return httpx.Response(200, json={"id": batch_id, "status": "completed", "results": results})

        monkeypatch.setattr(
            openrouter_highlight_batch.httpx,
            "AsyncClient",
            lambda **kwargs: real_async_client(
                base_url=kwargs["base_url"],
                transport=httpx.MockTransport(handler),
            ),
        )
        return state

    if provider == "ollama":
        def handler(request: httpx.Request):
            state["creates"] += 1
            body = json.loads(request.content)
            prompt = body["prompt"]
            # Prompts are tagged "KEY:<k>" in this matrix so Ollama maps per-key outcomes cleanly.
            key = prompt.split("KEY:", 1)[1].split()[0]
            outcome = outcomes[key]
            if outcome == "ok":
                return httpx.Response(200, json={"done": True, "done_reason": "stop", "response": GOOD_JSON})
            if outcome == "malformed":
                return httpx.Response(200, json={"done": True, "done_reason": "stop", "response": "{broken"})
            if outcome == "truncated":
                return httpx.Response(200, json={"done": True, "done_reason": "length", "response": GOOD_JSON})
            if outcome == "refusal":
                return httpx.Response(200, json={"done": True, "done_reason": "refusal", "response": ""})
            return httpx.Response(500, json={"error": "local error"})

        monkeypatch.setattr(
            ollama_highlight_batch.httpx,
            "AsyncClient",
            lambda **kwargs: real_async_client(
                base_url=kwargs["base_url"],
                transport=httpx.MockTransport(handler),
            ),
        )
        return state

    raise AssertionError(f"Unhandled provider {provider}")


def _google_operation(name: str, display_name: str, keys: list[str], outcomes: dict[str, str]) -> dict:
    items = []
    for key in keys:
        outcome = outcomes[key]
        if outcome == "error":
            items.append({"metadata": {"key": key}, "error": {"code": 8}})
        elif outcome == "malformed":
            items.append({"metadata": {"key": key}, "response": {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "{broken"}]}}]}})
        elif outcome == "truncated":
            items.append({"metadata": {"key": key}, "response": {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": GOOD_JSON}]}}]}})
        elif outcome == "refusal":
            items.append({"metadata": {"key": key}, "response": {"candidates": [{"finishReason": "SAFETY", "content": {"parts": []}}]}})
        else:
            items.append({"metadata": {"key": key}, "response": {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": GOOD_JSON}]}}]}})
    return {
        "name": name,
        "done": True,
        "metadata": {"displayName": display_name, "state": "JOB_STATE_SUCCEEDED"},
        "response": {"inlinedResponses": {"inlinedResponses": items}},
    }


def _openai_item(custom_id: str, outcome: str) -> dict:
    if outcome == "error":
        return {"custom_id": custom_id, "error": {"code": "server_error"}}
    if outcome == "malformed":
        return {"custom_id": custom_id, "response": {"status_code": 200, "body": {"status": "completed", "output_text": "{broken"}}}
    if outcome == "truncated":
        return {"custom_id": custom_id, "response": {"status_code": 200, "body": {
            "status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output_text": GOOD_JSON,
        }}}
    if outcome == "refusal":
        return {"custom_id": custom_id, "response": {"status_code": 200, "body": {
            "status": "completed", "output": [{"content": [{"type": "refusal", "refusal": "declined"}]}],
        }}}
    return {"custom_id": custom_id, "response": {"status_code": 200, "body": {"status": "completed", "output_text": GOOD_JSON}}}


def _openai_files(keys: list[str], outcomes: dict[str, str]) -> tuple[bytes, bytes]:
    out_lines, err_lines = [], []
    for key in keys:
        item = _openai_item(key, outcomes[key])
        if "error" in item:
            err_lines.append(json.dumps(item))
        else:
            out_lines.append(json.dumps(item))
    return (
        ("\n".join(out_lines) + "\n").encode() if out_lines else b"",
        ("\n".join(err_lines) + "\n").encode() if err_lines else b"",
    )


def _anthropic_result_item(custom_id: str, outcome: str):
    if outcome == "error":
        return SimpleNamespace(custom_id=custom_id, result=SimpleNamespace(type="errored"))
    if outcome == "malformed":
        msg = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="{broken")])
    elif outcome == "truncated":
        msg = SimpleNamespace(stop_reason="max_tokens", content=[SimpleNamespace(type="text", text=GOOD_JSON)])
    elif outcome == "refusal":
        msg = SimpleNamespace(stop_reason="refusal", content=[])
    else:
        msg = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=GOOD_JSON)])
    return SimpleNamespace(custom_id=custom_id, result=SimpleNamespace(type="succeeded", message=msg))


async def _drive_until_done(plan, *, cfg, saved, persist, prompts):
    first = True
    for _ in range(5):
        try:
            await advance_highlight_batch(
                plan,
                config=cfg,
                batch_id="matrix",
                window_key="wk",
                clip_length="auto",
                saved_windows=saved,
                persist=persist,
                prompts=prompts if first else None,
            )
            return
        except BatchPending:
            first = False
    raise AssertionError("Batch did not finish within 5 ticks")


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_matrix_full_success(monkeypatch, provider):
    outcomes = {"0": "ok", "1": "ok", "2": "ok"}
    _install_fake_provider(monkeypatch, provider, outcomes=outcomes)
    plan, saved = {}, {}

    async def persist(patch):
        plan.update(patch)

    prompts = {k: f"KEY:{k} Transcript" for k in outcomes}
    await _drive_until_done(plan, cfg=_config(provider), saved=saved, persist=persist, prompts=prompts)
    assert plan["ai_batch"] is None
    assert saved == {k: GOOD_ANALYSIS for k in outcomes}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_matrix_mixed_success_checkpoints_valid_and_retries_only_missing(monkeypatch, provider):
    outcomes = {"0": "ok", "1": "error"}
    _install_fake_provider(monkeypatch, provider, outcomes=outcomes)
    plan, saved = {}, {}

    async def persist(patch):
        plan.update(patch)

    prompts = {k: f"KEY:{k} Transcript" for k in outcomes}
    with pytest.raises(BatchError, match="incomplete results"):
        await _drive_until_done(plan, cfg=_config(provider), saved=saved, persist=persist, prompts=prompts)

    assert plan["ai_batch"] is None
    assert saved == {"0": GOOD_ANALYSIS}

    # Retry only submits the missing key ("1"), now succeeding.
    outcomes_retry = {"1": "ok"}
    _install_fake_provider(monkeypatch, provider, outcomes=outcomes_retry)
    await _drive_until_done(plan, cfg=_config(provider), saved=saved, persist=persist, prompts={"1": "KEY:1 Transcript"})
    assert saved == {"0": GOOD_ANALYSIS, "1": GOOD_ANALYSIS}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_matrix_rejects_malformed_truncated_and_refused_outputs(monkeypatch, provider):
    outcomes = {"0": "malformed", "1": "truncated", "2": "refusal"}
    _install_fake_provider(monkeypatch, provider, outcomes=outcomes)
    plan, saved = {}, {}

    async def persist(patch):
        plan.update(patch)

    prompts = {k: f"KEY:{k} Transcript" for k in outcomes}
    with pytest.raises(BatchError, match="incomplete results"):
        await _drive_until_done(plan, cfg=_config(provider), saved=saved, persist=persist, prompts=prompts)

    assert saved == {}
    assert plan["ai_batch"] is None
    last_result_key = next(k for k in plan if k.endswith("_batch_last_result"))
    failures = plan[last_result_key]["failures"]
    assert failures["invalid_output"] == 1
    assert failures["output_limit"] == 1
    if provider != "ollama":
        assert failures["refusal"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_matrix_cancellation(monkeypatch, provider):
    state = _install_fake_provider(monkeypatch, provider, outcomes={"0": "ok"})
    job_name = "batches/google-1" if provider == "google" else f"batch-{provider}-1"
    job = {"provider": provider, "name": job_name, "display_name": "supoclip-demo", "key_map": {"k_0": "0"}}
    await cancel_highlight_batch(job, _config(provider))
    if provider in {"google", "openai", "anthropic"}:
        assert state["cancels"] == [job_name]
    else:
        assert state["cancels"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_matrix_resume_after_restart_without_resubmitting(monkeypatch, provider):
    outcomes = {"0": "ok", "1": "ok"}
    state = _install_fake_provider(monkeypatch, provider, outcomes=outcomes, still_running_once=True)
    cfg = _config(provider)
    model = cfg.llm.split(":", 1)[1]
    saved = {}
    if provider == "ollama":
        # Simulated restart mid-queue: window 0 already saved, window 1 still pending.
        saved["0"] = GOOD_ANALYSIS
        plan = {"ai_batch": {
            "provider": "ollama", "model": model, "state": "processing", "name": None,
            "created_at": time.time(), "intent_at": time.time(), "window_key": "wk",
            "keys": ["0", "1"], "prompts": {"0": "KEY:0 A", "1": "KEY:1 B"},
            "budget": {"output_tokens": 8192}, "max_output_tokens": 8192, "clip_length": "auto",
        }}
    else:
        job_name = f"batches/{provider}-restored" if provider == "google" else f"batch-{provider}-restored"
        plan = {"ai_batch": {
            "provider": provider, "model": model, "state": "submitted", "name": job_name,
            "display_name": "supoclip-restored", "created_at": time.time(), "intent_at": time.time(),
            "window_key": "wk", "keys": ["0", "1"], "key_map": {"restored_0": "0", "restored_1": "1"},
            "budget": {"output_tokens": 8192}, "max_output_tokens": 8192,
        }}

    async def persist(patch):
        plan.update(patch)

    await _drive_until_done(plan, cfg=cfg, saved=saved, persist=persist, prompts=None)
    assert saved == {"0": GOOD_ANALYSIS, "1": GOOD_ANALYSIS}
    assert plan["ai_batch"] is None
    if provider == "ollama":
        # Only window 1 ran after restart; saved window 0 was not re-run.
        assert state["creates"] == 1
    else:
        assert state["creates"] == 0
        assert state["polls"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_matrix_ambiguous_submission_recovers_without_duplicate_create(monkeypatch, provider):
    outcomes = {"0": "ok", "1": "ok"} if provider != "ollama" else {"0": "ok", "1": "ok", "2": "ok"}
    state = _install_fake_provider(monkeypatch, provider, outcomes=outcomes, lose_create_reply=True)
    plan, saved = {}, {}

    async def persist(patch):
        plan.update(patch)

    prompts = {k: f"KEY:{k} Transcript" for k in outcomes}
    with pytest.raises(BatchPending):
        await advance_highlight_batch(
            plan, config=_config(provider), batch_id="matrix", window_key="wk",
            clip_length="auto", saved_windows=saved, persist=persist, prompts=prompts,
        )
    assert plan["ai_batch"] is not None
    if provider != "ollama":
        assert plan["ai_batch"]["name"] is None
        assert plan["ai_batch"]["state"] == "submitting"

    await _drive_until_done(plan, cfg=_config(provider), saved=saved, persist=persist, prompts=None)
    assert saved == {k: GOOD_ANALYSIS for k in outcomes}
    assert plan["ai_batch"] is None
    if provider == "ollama":
        # 2 windows in tick 1 + 1 remaining window in tick 2 = 3 calls total, zero duplicates.
        assert state["creates"] == 3
    else:
        assert state["creates"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", PROVIDERS)
async def test_get_most_relevant_parts_preserves_batch_pending_and_error(monkeypatch, provider):
    """Regression: ai.py must never wrap non-Gemini BatchPending/BatchError in RuntimeError."""
    pending_cls = {
        "google": gemini_highlight_batch.GeminiBatchPending,
        "openai": openai_highlight_batch.OpenAIBatchPending,
        "anthropic": anthropic_highlight_batch.AnthropicBatchPending,
        "openrouter": openrouter_highlight_batch.OpenRouterBatchPending,
        "ollama": ollama_highlight_batch.OllamaBatchPending,
    }[provider]
    error_cls = {
        "google": gemini_highlight_batch.GeminiBatchError,
        "openai": openai_highlight_batch.OpenAIBatchError,
        "anthropic": anthropic_highlight_batch.AnthropicBatchError,
        "openrouter": openrouter_highlight_batch.OpenRouterBatchError,
        "ollama": ollama_highlight_batch.OllamaBatchError,
    }[provider]

    monkeypatch.setattr(ai, "get_transcript_agent", lambda *_: object())
    transcript = "[00:00 - 00:30] First window.\n[16:00 - 16:30] Second window."

    with pytest.raises(pending_cls):
        await ai.get_most_relevant_parts_by_transcript(
            transcript,
            saved_windows={},
            batch_windows=AsyncMock(side_effect=pending_cls()),
        )

    with pytest.raises(error_cls, match="safe provider error"):
        await ai.get_most_relevant_parts_by_transcript(
            transcript,
            saved_windows={},
            batch_windows=AsyncMock(side_effect=error_cls("safe provider error")),
        )
