from types import SimpleNamespace

import pytest

from src.model_capabilities import documented_capabilities, plan_batch_budget
from src.services import anthropic_highlight_batch as batches


def test_claude_requests_have_stable_safe_ids_and_schema():
    budget = plan_batch_budget(documented_capabilities("anthropic", "claude-sonnet-5-5"))
    requests, key_map = batches.build_requests({"window:1": "Transcript"}, "System", "claude-sonnet-5-5", budget, "intent")
    assert key_map == {"intent_0": "window:1"}
    params = requests[0]["params"]
    assert params["max_tokens"] == budget.output_tokens
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["output_config"]["format"]["schema"]["additionalProperties"] is False


@pytest.mark.asyncio
async def test_claude_batch_submits_polls_and_checkpoints_mixed_results(monkeypatch):
    plan = {}
    saved = {}
    calls = []

    async def result_stream():
        yield SimpleNamespace(custom_id=plan["ai_batch"]["key_map"].keys().__iter__().__next__(),
                              result=SimpleNamespace(type="succeeded", message=SimpleNamespace(
                                  stop_reason="end_turn", content=[SimpleNamespace(
                                      type="text", text='{"most_relevant_segments":[],"summary":"ok","key_topics":[]}',
                                  )],
                              )))
        second = list(plan["ai_batch"]["key_map"])[1]
        yield SimpleNamespace(custom_id=second, result=SimpleNamespace(type="errored"))

    class FakeBatches:
        async def create(self, *, requests):
            calls.append("create")
            assert len(requests) == 2
            assert plan["ai_batch"]["state"] == "submitting"
            return SimpleNamespace(id="batch-synthetic")

        async def retrieve(self, name):
            calls.append("retrieve")
            return SimpleNamespace(id=name, processing_status="ended")

        async def results(self, name):
            calls.append("results")
            return result_stream()

    class FakeClient:
        def __init__(self, **kwargs):
            self.messages = SimpleNamespace(batches=FakeBatches())

        async def close(self):
            pass

    monkeypatch.setattr(batches.anthropic, "AsyncAnthropic", FakeClient)

    async def persist(patch):
        plan.update(patch)

    options = dict(api_key="synthetic-key", model="claude-sonnet-5-5", batch_id="demo",
                   window_key="same", clip_length="auto", saved_windows=saved, persist=persist)
    with pytest.raises(batches.AnthropicBatchPending):
        await batches.advance_anthropic_highlights(plan, prompts={"one": "First", "two": "Second"}, **options)
    with pytest.raises(batches.AnthropicBatchError, match="incomplete results"):
        await batches.advance_anthropic_highlights(plan, **options)
    assert calls == ["create", "retrieve", "results"]
    assert saved == {"one": {"most_relevant_segments": [], "summary": "ok", "key_topics": []}}
    assert plan["ai_batch"] is None
    assert plan["anthropic_batch_last_result"]["failures"] == {"provider_error": 1}


@pytest.mark.asyncio
async def test_ambiguous_claude_submission_matches_unique_result_key():
    async def candidates():
        yield SimpleNamespace(id="other", processing_status="in_progress")
        yield SimpleNamespace(id="batch-synthetic", processing_status="ended")

    async def results():
        yield SimpleNamespace(custom_id="intent_0")

    class FakeBatches:
        def list(self, **kwargs):
            return candidates()

        async def results(self, name):
            assert name == "batch-synthetic"
            return results()

    client = SimpleNamespace(messages=SimpleNamespace(batches=FakeBatches()))
    found = await batches._find_batch(client, {"key_map": {"intent_0": "one"}})
    assert found.id == "batch-synthetic"
