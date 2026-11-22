import json
from types import SimpleNamespace

import pytest

from src.ai import TranscriptAnalysis
from src.ai_output import OutputFailure
from src.model_capabilities import plan_batch_budget, documented_capabilities
from src.openai_batch import build_batch_jsonl, openai_results_from_output
from src.services import openai_highlight_batch as batches


def test_build_batch_jsonl_uses_responses_and_structured_output():
    budget = plan_batch_budget(documented_capabilities("openai", "gpt-5-mini"))
    prompts = {"window-1": "Transcript text"}
    keys, jsonl = build_batch_jsonl(
        prompts,
        "System prompt",
        TranscriptAnalysis.model_json_schema(),
        "gpt-5-mini",
        budget,
    )

    assert keys == ["window-1"]
    line = json.loads(jsonl.decode().strip())
    assert line["custom_id"] == "window-1"
    assert line["method"] == "POST"
    assert line["url"] == "/v1/responses"
    assert line["body"]["model"] == "gpt-5-mini"
    assert line["body"]["text"]["format"]["type"] == "json_schema"
    assert line["body"]["text"]["format"]["strict"] is True
    schema = line["body"]["text"]["format"]["schema"]
    for node in [schema, *schema["$defs"].values()]:
        assert node["additionalProperties"] is False
        assert set(node["required"]) == set(node["properties"])
        assert all("default" not in field for field in node["properties"].values())


def test_openai_output_matches_custom_ids_and_rejects_duplicate_keys():
    valid = '{"custom_id":"one","response":{"status_code":200,"body":{"output_text":"{\\"most_relevant_segments\\":[],\\"summary\\":\\"ok\\\",\\"key_topics\\":[]}"}}}'
    duplicate = valid.replace('"custom_id":"one"', '"custom_id":"one"', 1)
    error = '{"custom_id":"two","response":{"status_code":500,"body":{"error":{"message":"failed"}}}}'
    output = ("\n".join([valid, duplicate, error]) + "\n").encode()

    results = dict(openai_results_from_output(output, ["one", "two"]))
    assert [key for key, _ in openai_results_from_output(output, ["one", "two"])] == ["one", "one", "two"]
    assert results["two"] is OutputFailure.PROVIDER_ERROR


def test_collector_rejects_duplicate_and_malformed_output():
    good = {"most_relevant_segments": [], "summary": "Complete", "key_topics": []}
    lines = [
        {"custom_id": "duplicate", "response": {"status_code": 200, "body": {"output_text": json.dumps(good)}}},
        {"custom_id": "duplicate", "response": {"status_code": 200, "body": {"output_text": json.dumps(good)}}},
        {"custom_id": "malformed", "response": {"status_code": 200, "body": {"output_text": "{broken"}}},
    ]
    output = ("\n".join(json.dumps(line) for line in lines) + "\n").encode()
    completed, failures = batches.collect_openai_analyses(output, ["duplicate", "malformed", "missing"])
    assert completed == {}
    assert failures == {"duplicate_output": 1, "invalid_output": 1, "missing_output": 1}


@pytest.mark.asyncio
async def test_lost_submission_reply_recovers_and_saves_mixed_results(monkeypatch):
    plan = {}
    saved = {"already": {"summary": "Saved earlier"}}
    calls = []
    good = {"most_relevant_segments": [], "summary": "Complete", "key_topics": []}
    output = (json.dumps({"custom_id": "one", "response": {
        "status_code": 200, "body": {"output": [{"content": [{"type": "output_text", "text": json.dumps(good)}]}]},
    }}) + "\n").encode()
    errors = (json.dumps({"custom_id": "two", "error": {"code": "provider_error"}}) + "\n").encode()

    class FakeFiles:
        async def create(self, **kwargs):
            calls.append("upload")
            assert plan["ai_batch"]["state"] == "submitting"
            assert b'"custom_id": "one"' in kwargs["file"][1]
            return SimpleNamespace(id="file-input")

        async def content(self, file_id):
            calls.append(f"content:{file_id}")
            return SimpleNamespace(content=output if file_id == "file-output" else errors)

    class FakeBatches:
        async def create(self, **kwargs):
            calls.append("create")
            assert plan["ai_batch"]["input_file_id"] == kwargs["input_file_id"]
            raise TimeoutError("lost reply")

        async def list(self, **kwargs):
            calls.append("list")
            return SimpleNamespace(data=[SimpleNamespace(
                id="batch-recovered", status="completed", output_file_id="file-output",
                error_file_id="file-errors", metadata={"supoclip_batch": plan["ai_batch"]["display_name"]},
            )])

    class FakeClient:
        def __init__(self, **kwargs):
            self.files = FakeFiles()
            self.batches = FakeBatches()

        async def close(self):
            pass

    monkeypatch.setattr(batches, "AsyncOpenAI", FakeClient)

    async def persist(patch):
        plan.update(patch)

    options = dict(api_key="synthetic-key", model="gpt-5-mini", batch_id="demo",
                   window_key="same", clip_length="auto", saved_windows=saved, persist=persist)
    with pytest.raises(batches.OpenAIBatchPending):
        await batches.advance_openai_highlights(plan, prompts={"one": "First", "two": "Second"}, **options)
    with pytest.raises(batches.OpenAIBatchError, match="incomplete results"):
        await batches.advance_openai_highlights(plan, **options)

    assert calls == ["upload", "create", "list", "content:file-output", "content:file-errors"]
    assert plan["ai_batch"] is None
    assert saved == {"already": {"summary": "Saved earlier"}, "one": good}
    assert plan["openai_batch_last_result"]["failures"] == {"provider_error": 1}


@pytest.mark.asyncio
async def test_recovery_searches_later_batch_pages():
    match = SimpleNamespace(id="batch-recovered", metadata={"supoclip_batch": "saved-intent"})

    class FirstPage:
        data = [SimpleNamespace(id="other", metadata={"supoclip_batch": "other"})]

        def has_next_page(self):
            return True

        async def get_next_page(self):
            return SimpleNamespace(data=[match], has_next_page=lambda: False)

    class FakeBatches:
        async def list(self, **kwargs):
            return FirstPage()

    found = await batches._find_batch(SimpleNamespace(batches=FakeBatches()), {"display_name": "saved-intent"})
    assert found is match
