import json

import httpx
import pytest

from src.ai import TranscriptAnalysis
from src.gemini_batch import GeminiBatchError, GeminiBatchPending, build_inline_batch
from src.model_capabilities import ModelCapabilities, plan_batch_budget
from src.services import gemini_highlight_batch as batches


@pytest.mark.parametrize(("model_limit", "budget", "clip_limit"), [(65536, 8192, 5), (4096, 4096, 2), (1024, 1024, 1)])
def test_analysis_request_uses_bounded_inline_gemini_schema(model_limit, budget, clip_limit):
    capabilities = ModelCapabilities(
        "google", "gemini-3-flash-preview", model_limit, 1_048_576, "provider_metadata",
    )
    _, items = build_inline_batch(
        {"25": "Transcript"}, "Analyze", TranscriptAnalysis.model_json_schema(), "gemini-3-flash-preview",
        capabilities=capabilities, budget=plan_batch_budget(capabilities),
    )
    request = items[0]["request"]
    config = request["generationConfig"]
    schema = config["responseSchema"]
    assert schema["type"] == "OBJECT"
    assert set(schema["required"]) == {"most_relevant_segments", "summary", "key_topics"}
    segments = schema["properties"]["most_relevant_segments"]
    assert segments["type"] == "ARRAY" and segments["maxItems"] == str(clip_limit)
    assert segments["items"]["type"] == "OBJECT"
    assert segments["items"]["properties"]["virality"]["type"] == "OBJECT"
    assert segments["items"]["properties"]["hook_title"]["nullable"] is True
    assert "$ref" not in json.dumps(schema)
    assert config["maxOutputTokens"] == budget
    assert config["thinkingConfig"] == {"thinkingLevel": "LOW"}
    assert f"at most {clip_limit} clip candidates" in request["systemInstruction"]["parts"][0]["text"]


def test_recovers_wrapped_candidates_and_rejects_truncated_or_timestamp_only_results():
    candidate = {"start_time": "02:00", "end_time": "02:24", "text": "A complete moment from the recording."}
    legacy = [{"most_relevant_segments": [json.dumps(candidate), "03:12"], "summary": "A story", "key_topics": ["story"]}]

    def reply(key, value, reason="STOP"):
        return {"metadata": {"key": key}, "response": {"candidates": [{
            "finishReason": reason, "content": {"parts": [{"text": json.dumps(value)}]},
        }]}}

    operation = {"response": {"inlinedResponses": {"inlinedResponses": [
        reply("0", legacy), reply("1", legacy, "MAX_TOKENS"),
        reply("2", {"most_relevant_segments": ["02:00", "02:24"], "summary": "", "key_topics": []}),
    ]}}}
    completed, failures = batches.collect_gemini_analyses(operation, ["0", "1", "2", "3"])
    assert list(completed) == ["0"]
    assert completed["0"]["most_relevant_segments"][0]["text"] == candidate["text"]
    assert failures == {"output_limit": 1, "invalid_output": 1, "missing_output": 1}


def test_batch_validation_does_not_assign_missing_or_duplicate_ids_to_other_windows():
    good = {"most_relevant_segments": [], "summary": "Complete", "key_topics": []}

    def reply(key):
        item = {"response": {"candidates": [{"content": {"parts": [{"text": json.dumps(good)}]}}]}}
        if key is not None:
            item["metadata"] = {"key": key}
        return item

    operation = {"response": {"inlinedResponses": [reply("2"), reply(None), reply("0"), reply("0")]}}
    keys = ["0", "1", "2", "3"]
    completed, failures = batches.collect_gemini_analyses(operation, keys)

    assert completed == {"2": good}
    assert failures == {"duplicate_output": 1, "missing_output": 2}


@pytest.mark.asyncio
async def test_lost_submission_reply_is_recovered_and_partial_success_is_saved(monkeypatch):
    plan = {}
    completed = {"0": {"summary": "Already saved"}}
    methods = []
    published_name = None
    good = {"most_relevant_segments": [], "summary": "Window complete", "key_topics": []}

    def provider(request):
        nonlocal published_name
        methods.append((request.method, request.url.path))
        if request.url.path == "/v1beta/models/gemini-3-flash-preview":
            return httpx.Response(200, json={"outputTokenLimit": 65536})
        if request.method == "POST":
            published_name = json.loads(request.content)["batch"]["displayName"]
            assert published_name == plan["ai_batch"]["display_name"]
            assert plan["ai_batch"]["name"] is None
            assert plan["ai_batch"]["provider"] == "google"
            assert plan["ai_batch"]["state"] == "submitting"
            raise httpx.ReadTimeout("lost response")
        assert request.url.path == "/v1beta/batches"
        return httpx.Response(200, json={"operations": [{
            "name": "batches/recovered", "metadata": {"displayName": published_name, "state": "JOB_STATE_SUCCEEDED", "output": {
                "inlinedResponses": {"inlinedResponses": [
                    {"metadata": {"key": "2"}, "error": {"code": 8}},
                    {"metadata": {"key": "1"}, "response": {"candidates": [{"content": {"parts": [
                        {"thought": True, "text": "ignore"}, {"text": json.dumps(good)},
                    ]}}]}},
                ]},
            }},
        }]})

    monkeypatch.setattr(batches, "gemini_http_client", lambda *_args: httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/v1beta/", transport=httpx.MockTransport(provider),
    ))

    async def persist(patch):
        plan.update(patch)

    options = dict(api_key="test-key", model="gemini-3-flash-preview", batch_id="demo", window_key="same",
                   clip_length="auto", saved_windows=completed, persist=persist)
    with pytest.raises(GeminiBatchPending):
        await batches.advance_gemini_highlights(plan, prompts={"1": "Window one", "2": "Window two"}, **options)
    with pytest.raises(GeminiBatchError, match="returned incomplete results"):
        await batches.advance_gemini_highlights(plan, **options)
    assert methods == [
        ("GET", "/v1beta/models/gemini-3-flash-preview"),
        ("POST", "/v1beta/models/gemini-3-flash-preview:batchGenerateContent"),
        ("GET", "/v1beta/batches"),
    ]
    assert plan["ai_batch"] is None
    assert plan["gemini_batch"] is None
    assert plan["analysis_windows"] == completed == {"0": {"summary": "Already saved"}, "1": good}
    assert plan["gemini_batch_last_result"]["name"] == "batches/recovered"
    assert plan["gemini_batch_last_result"]["failures"] == {"provider_error": 1}
    assert plan["gemini_batch_last_result"]["max_output_tokens"] == 8192


@pytest.mark.asyncio
async def test_gemini_batch_rejection_preserves_checkpoint_and_allows_normal_retry(monkeypatch):
    plan = {}
    saved = {"0": {"summary": "Already saved"}}

    async def persist(patch):
        plan.update(patch)

    def provider(request):
        if request.method == "GET":
            return httpx.Response(200, json={"outputTokenLimit": 65536})
        return httpx.Response(403, json={"error": {"message": "private provider details"}})

    monkeypatch.setattr(batches, "gemini_http_client", lambda *_args: httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/v1beta/", transport=httpx.MockTransport(provider),
    ))
    with pytest.raises(GeminiBatchError, match="Check billing and Batch API access"):
        await batches.advance_gemini_highlights(
            plan, api_key="test-key", model="gemini-3-flash-preview", batch_id="demo", window_key="same",
            clip_length="auto", saved_windows=saved, persist=persist, prompts={"1": "Missing window"},
        )
    assert plan["ai_batch"] is None
    assert plan["gemini_batch"] is None
    assert saved == {"0": {"summary": "Already saved"}}


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "metadata"), [
    (200, {}), (200, {"outputTokenLimit": 0}), (200, {"outputTokenLimit": True}), (503, {}),
])
async def test_missing_model_limit_leaves_checkpoint_ready_for_retry(monkeypatch, status, metadata):
    saved = {"0": {"summary": "Already saved"}}
    methods = []

    def provider(request):
        methods.append(request.method)
        return httpx.Response(status, json=metadata)

    async def persist(_patch):
        pytest.fail("Should verify the model's output limit before creating a submission intent")

    monkeypatch.setattr(batches, "gemini_http_client", lambda *_args: httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/v1beta/", transport=httpx.MockTransport(provider),
    ))
    with pytest.raises(GeminiBatchError, match="model's output limit"):
        await batches.advance_gemini_highlights(
            {}, api_key="test-key", model="gemini-3-flash-preview", batch_id="demo", window_key="same",
            clip_length="auto", saved_windows=saved, persist=persist, prompts={"1": "Missing window"},
        )
    assert methods == ["GET"]
    assert saved == {"0": {"summary": "Already saved"}}


@pytest.mark.asyncio
async def test_cancel_targets_the_saved_google_job(monkeypatch):
    requests = []

    def provider(request):
        requests.append((request.method, request.url.path))
        return httpx.Response(204)

    monkeypatch.setattr(batches, "gemini_http_client", lambda *_args, **_kwargs: httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/v1beta/", transport=httpx.MockTransport(provider),
    ))
    await batches.cancel_gemini_highlights({"name": "batches/pending-job"}, "test-key")
    assert requests == [("POST", "/v1beta/batches/pending-job:cancel")]
