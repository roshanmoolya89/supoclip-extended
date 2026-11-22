"""OpenAI Responses API transport for JSONL structured analysis batches."""

import json
from collections.abc import Iterator

from .ai_batch import BatchError, BatchPending
from .ai_output import OutputFailure, completion_failure
from .model_capabilities import BatchBudget, documented_capabilities


class OpenAIBatchError(BatchError):
    """A safe, actionable OpenAI Batch error for the task page."""


class OpenAIBatchPending(BatchPending):
    """The worker can release its slot and check again later."""


def strict_schema(node: dict) -> dict:
    """Adapt a Pydantic schema to the strict Responses JSON Schema subset."""
    result = {key: value for key, value in node.items() if key != "default"}
    if result.get("type") == "object":
        result["additionalProperties"] = False
        result["required"] = list(result.get("properties", {}))
    for key, value in list(result.items()):
        if isinstance(value, dict):
            result[key] = strict_schema(value)
        elif isinstance(value, list):
            result[key] = [strict_schema(item) if isinstance(item, dict) else item for item in value]
    return result


def build_batch_jsonl(
    prompts: dict[str, str],
    system: str,
    schema: dict,
    model: str,
    budget: BatchBudget,
) -> tuple[list[str], bytes]:
    """Build one Responses API JSONL request per transcript window."""
    schema = strict_schema(schema)
    for node in (schema,):
        properties = node.get("properties") or {}
        relevant = properties.get("most_relevant_segments")
        if isinstance(relevant, dict):
            relevant["maxItems"] = budget.max_clips
        key_topics = properties.get("key_topics")
        if isinstance(key_topics, dict):
            key_topics["maxItems"] = 8

    system += (
        f"\n\nReturn at most {budget.max_clips} clip candidates, even if the window asks for more. "
        "Keep the summary and score explanations brief."
    )
    lines = []
    keys = []
    size = 0
    for key, prompt in prompts.items():
        if len(lines) >= budget.max_requests:
            break
        body = {
            "model": model,
            "input": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "transcript_analysis",
                    "schema": schema,
                    "strict": True,
                }
            },
            "max_output_tokens": budget.output_tokens,
        }
        line = json.dumps({"custom_id": key, "method": "POST", "url": "/v1/responses", "body": body},
                          ensure_ascii=False)
        encoded = (line + "\n").encode()
        size += len(encoded)
        if size > budget.inline_bytes:
            break
        keys.append(key)
        lines.append(line)
    if not keys:
        raise OpenAIBatchError("A transcript window exceeds the OpenAI Batch request limit.")
    return keys, ("\n".join(lines) + "\n").encode()


def openai_capabilities(model: str):
    return documented_capabilities("openai", model)


def openai_results_from_output(output: bytes, keys: list[str]) -> Iterator[tuple[str, str | OutputFailure]]:
    """Read the JSONL output file, matching only by stable custom_id."""
    for raw in output.decode("utf-8", errors="replace").splitlines():
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        key = item.get("custom_id")
        if not isinstance(key, str) or key not in keys:
            continue
        if item.get("error"):
            yield key, OutputFailure.PROVIDER_ERROR
            continue
        response = item.get("response") or {}
        status = response.get("status_code")
        if status not in (None, 200):
            yield key, OutputFailure.PROVIDER_ERROR
            continue
        body = response.get("body") or {}
        if isinstance(body, dict) and body.get("error"):
            yield key, OutputFailure.PROVIDER_ERROR
            continue
        if body.get("status") == "incomplete":
            details = body.get("incomplete_details")
            reason = details.get("reason") if isinstance(details, dict) else None
            yield key, completion_failure(reason or "MAX_TOKENS")
            continue
        text = body.get("output_text")
        if isinstance(text, str) and text:
            yield key, text
            continue
        parts = body.get("output")
        if isinstance(parts, list):
            if any(
                isinstance(part, dict) and part.get("type") == "refusal"
                for output_item in parts
                if isinstance(output_item, dict)
                for part in (output_item.get("content") or [])
            ):
                yield key, OutputFailure.REFUSAL
                continue
            text = "".join(
                part.get("text", "")
                for output_item in parts
                if isinstance(output_item, dict)
                for part in (output_item.get("content") or [])
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
            if text:
                yield key, text
                continue
        yield key, OutputFailure.EMPTY


def openai_errors_from_output(output: bytes, keys: list[str]) -> Iterator[tuple[str, OutputFailure]]:
    """Include keyed per-request errors in the same duplicate-aware collector."""
    for raw in output.decode("utf-8", errors="replace").splitlines():
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("custom_id") in keys:
            yield item["custom_id"], OutputFailure.PROVIDER_ERROR
