import json

import httpx
import pytest

from src.model_capabilities import documented_capabilities, plan_batch_budget
from src.services import openrouter_highlight_batch as batches


def test_openrouter_payload_keeps_routing_policy_and_stable_keys():
    budget = plan_batch_budget(documented_capabilities("openrouter", "anthropic/claude-sonnet-5.5"))
    payload, key_map = batches.build_payload(
        {"window:1": "Transcript"}, "System", "anthropic/claude-sonnet-5.5", budget, "intent",
    )
    assert list(payload) == ["endpoint", "model", "provider", "requests"]
    assert payload["provider"]["data_collection"] == "deny"
    assert key_map == {"intent_0": "window:1"}
    assert payload["requests"][0]["body"]["text"]["format"]["strict"] is True


@pytest.mark.asyncio
async def test_openrouter_batch_submits_and_saves_mixed_results(monkeypatch):
    plan = {}
    saved = {}
    calls = []

    def provider(request):
        calls.append((request.method, request.url.path))
        if request.url.path.endswith("/endpoints"):
            return httpx.Response(200, json={"data": {"endpoints": [{
                "supported_parameters": ["structured_outputs"],
                "max_completion_tokens": 4096, "context_length": 100000,
            }]}})
        if request.method == "POST":
            payload = json.loads(request.content)
            assert plan["ai_batch"]["state"] == "submitting"
            assert payload["requests"][0]["custom_id"] in plan["ai_batch"]["key_map"]
            return httpx.Response(202, json={"id": "batch-synthetic", "status": "validating"})
        first, second = plan["ai_batch"]["key_map"]
        return httpx.Response(200, json={"id": "batch-synthetic", "status": "completed", "results": [
            {"custom_id": first, "response": {"status_code": 200, "body": {
                "status": "completed", "output_text": '{"most_relevant_segments":[],"summary":"ok","key_topics":[]}',
            }}},
            {"custom_id": second, "error": {"type": "provider_error"}},
        ]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(batches.httpx, "AsyncClient", lambda **kwargs: real_client(
        base_url=kwargs["base_url"], transport=httpx.MockTransport(provider),
    ))

    async def persist(patch):
        plan.update(patch)

    options = dict(api_key="synthetic-key", model="anthropic/claude-sonnet-5.5",
                   batch_id="demo", window_key="same", clip_length="auto",
                   saved_windows=saved, persist=persist)
    with pytest.raises(batches.OpenRouterBatchPending):
        await batches.advance_openrouter_highlights(plan, prompts={"one": "First", "two": "Second"}, **options)
    with pytest.raises(batches.OpenRouterBatchError, match="incomplete results"):
        await batches.advance_openrouter_highlights(plan, **options)
    assert calls == [
        ("GET", "/api/v1/models/anthropic/claude-sonnet-5.5/endpoints"),
        ("POST", "/api/v1/batches"), ("GET", "/api/v1/batches/batch-synthetic"),
    ]
    assert plan["openrouter_batch_last_result"]["budget"]["output_tokens"] == 4096
    assert saved == {"one": {"most_relevant_segments": [], "summary": "ok", "key_topics": []}}
    assert plan["ai_batch"] is None
    assert plan["openrouter_batch_last_result"]["failures"] == {"provider_error": 1}


@pytest.mark.asyncio
async def test_lost_openrouter_submit_reply_recovers_without_second_post(monkeypatch):
    plan = {}
    calls = []

    def provider(request):
        calls.append(request.method)
        if request.url.path.endswith("/endpoints"):
            return httpx.Response(200, json={"data": {"endpoints": [{
                "supported_parameters": ["structured_outputs"],
                "max_completion_tokens": 8192,
            }]}})
        if request.method == "POST":
            raise httpx.ReadTimeout("lost reply")
        if request.url.path == "/api/v1/batches":
            return httpx.Response(200, json={"data": [{"id": "batch-synthetic", "status": "completed"}],
                                            "has_more": False})
        key = next(iter(plan["ai_batch"]["key_map"]))
        return httpx.Response(200, json={"id": "batch-synthetic", "status": "completed", "results": [{
            "custom_id": key, "response": {"status_code": 200, "body": {
                "output_text": '{"most_relevant_segments":[],"summary":"ok","key_topics":[]}',
            }},
        }]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(batches.httpx, "AsyncClient", lambda **kwargs: real_client(
        base_url=kwargs["base_url"], transport=httpx.MockTransport(provider),
    ))

    async def persist(patch):
        plan.update(patch)

    options = dict(api_key="synthetic-key", model="anthropic/claude-sonnet-5.5",
                   batch_id="demo", window_key="same", clip_length="auto",
                   saved_windows={}, persist=persist)
    with pytest.raises(batches.OpenRouterBatchPending):
        await batches.advance_openrouter_highlights(plan, prompts={"one": "Transcript"}, **options)
    await batches.advance_openrouter_highlights(plan, **options)
    assert calls.count("POST") == 1
    assert plan["ai_batch"] is None
    assert plan["analysis_windows"]["one"]["summary"] == "ok"
