"""Gemini Developer API transport for inline structured analysis batches."""

import json
import re
from collections.abc import Iterator

import httpx

from .ai_batch import BatchError, BatchPending
from .ai_output import OutputFailure, completion_failure
from .model_capabilities import (
    INLINE_REQUEST_BUDGET_BYTES,
    BatchBudget,
    ModelCapabilities,
    capabilities_from_metadata,
    plan_batch_budget,
)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/"
WAITING_MESSAGE = "Waiting for Gemini batch analysis..."
INLINE_LIMIT_BYTES = INLINE_REQUEST_BUDGET_BYTES
MODEL_ID = re.compile(r"gemini-[A-Za-z0-9._-]+")
JOB_NAME = re.compile(r"batches/[A-Za-z0-9_-]+")


class GeminiBatchPending(BatchPending):
    """The worker can release its slot and check again later."""


class GeminiBatchError(BatchError):
    """A safe, actionable Gemini Batch error for the task page."""


class GeminiBatchHTTPError(RuntimeError):
    def __init__(self, status: int):
        self.status = status
        super().__init__(f"Gemini Batch HTTP {status}")


def batch_job_name(operation: dict) -> str | None:
    name = operation.get("name")
    return name if isinstance(name, str) and JOB_NAME.fullmatch(name) else None


def _response_schema(schema: dict, max_clips: int) -> dict:
    """Translate the local contract to an inline Gemini responseSchema."""
    definitions = schema.get("$defs", {})

    def convert(node):
        if "$ref" in node:
            node = {**definitions[node["$ref"].rsplit("/", 1)[-1]], **{k: v for k, v in node.items() if k != "$ref"}}
        if "anyOf" in node:
            non_null = [variant for variant in node["anyOf"] if variant.get("type") != "null"]
            return {**convert(non_null[0]), "nullable": True}
        result = {"type": node["type"].upper()}
        for key in ("description", "required", "enum", "minimum", "maximum"):
            if key in node:
                result[key] = node[key]
        if "properties" in node:
            result["properties"] = {key: convert(field) for key, field in node["properties"].items()}
        if "items" in node:
            result["items"] = convert(node["items"])
        return result

    result = convert(schema)
    result["properties"]["most_relevant_segments"]["maxItems"] = str(max_clips)
    result["properties"]["key_topics"]["maxItems"] = "8"
    return result


def build_inline_batch(
    prompts: dict[str, str], system: str, schema: dict, model: str, *,
    capabilities: ModelCapabilities, budget: BatchBudget | None = None,
) -> tuple[list[str], list[dict]]:
    """Pack windows below the inline limit and keep their original indexes."""
    budget = budget or plan_batch_budget(capabilities)
    keys, requests = [], []
    size = 1024  # The outer request and display name.
    max_output_tokens = budget.output_tokens
    max_clips = budget.max_clips
    system += (
        f"\n\nReturn at most {max_clips} clip candidates, even if the window asks for more. "
        "Keep the summary and score explanations brief."
    )
    config = {
        "responseMimeType": "application/json",
        "responseSchema": _response_schema(schema, max_clips),
        "maxOutputTokens": max_output_tokens,
    }
    if model.startswith("gemini-3"):
        config["thinkingConfig"] = {"thinkingLevel": "LOW"}
    for key, prompt in prompts.items():
        if len(requests) >= budget.max_requests:
            break
        item = {
            "metadata": {"key": key},
            "request": {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": config,
            },
        }
        size += len(json.dumps(item, ensure_ascii=False).encode()) + 2
        if size > budget.inline_bytes:
            break
        keys.append(key)
        requests.append(item)
    if not keys:
        raise GeminiBatchError("A transcript window exceeds the Gemini Batch inline request limit.")
    return keys, requests


def inline_results(operation: dict, keys: list[str]) -> Iterator[tuple[str, str | OutputFailure]]:
    """Read candidate text by key, or by order when all results are unkeyed."""
    response = operation.get("response") or {}
    output = (operation.get("metadata") or {}).get("output") or {}
    results = response.get("inlinedResponses") or output.get("inlinedResponses") or []
    if isinstance(results, dict):
        results = results.get("inlinedResponses", [])
    if not isinstance(results, list):
        return

    def result_key(item: dict) -> str | None:
        metadata = item.get("metadata")
        return metadata.get("key") if isinstance(metadata, dict) else None

    positional = len(results) == len(keys) and all(
        isinstance(item, dict) and result_key(item) is None for item in results
    )
    for index, item in enumerate(results):
        if not isinstance(item, dict):
            continue
        key = keys[index] if positional else result_key(item)
        if not isinstance(key, str):
            continue
        if item.get("error"):
            yield key, OutputFailure.PROVIDER_ERROR
            continue
        response = item.get("response")
        candidates = response.get("candidates") if isinstance(response, dict) else None
        if candidates:
            if not isinstance(candidates, list) or not isinstance(candidates[0], dict):
                yield key, OutputFailure.INVALID
                continue
            candidate = candidates[0]
            if failure := completion_failure(candidate.get("finishReason")):
                yield key, failure
                continue
            content = candidate.get("content")
            parts = content.get("parts") if isinstance(content, dict) else None
            if parts is not None and not isinstance(parts, list):
                yield key, OutputFailure.INVALID
                continue
            content = "".join(
                part["text"] for part in parts or []
                if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought")
            )
            if content:
                yield key, content
                continue
        yield key, OutputFailure.EMPTY


class GeminiBatchClient:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        response = await self.client.request(method, path, **kwargs)
        if not response.is_success:
            raise GeminiBatchHTTPError(response.status_code)
        if response.status_code == 204 or not response.content:
            return {}
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Unexpected Gemini Batch response")
        return payload

    @staticmethod
    def _model_path(model: str) -> str:
        if not MODEL_ID.fullmatch(model):
            raise GeminiBatchError("Choose a Gemini Developer API model for batch analysis.")
        return f"models/{model}"

    async def capabilities(self, model: str) -> ModelCapabilities:
        metadata = await self._request("GET", self._model_path(model))
        return capabilities_from_metadata(
            "google", model,
            output_tokens=metadata.get("outputTokenLimit"),
            context_tokens=metadata.get("inputTokenLimit"),
        )

    async def output_token_limit(self, model: str) -> int:
        return (await self.capabilities(model)).output_tokens

    async def create(self, model: str, display_name: str, requests: list[dict]) -> dict:
        return await self._request("POST", f"{self._model_path(model)}:batchGenerateContent", json={
            "batch": {"displayName": display_name, "inputConfig": {"requests": {"requests": requests}}},
        })

    async def get(self, name: str) -> dict:
        if not JOB_NAME.fullmatch(name):
            raise GeminiBatchError("The saved Gemini Batch job identifier is invalid.")
        return await self._request("GET", name)

    async def find(self, display_name: str) -> dict | None:
        params = {"pageSize": 50}
        for _ in range(3):
            page = await self._request("GET", "batches", params=params)
            for operation in page.get("operations", []):
                metadata = operation.get("metadata") or {}
                if (metadata.get("displayName") or operation.get("displayName")) == display_name and batch_job_name(operation):
                    return operation
            page_token = page.get("nextPageToken")
            if not page_token:
                break
            params["pageToken"] = page_token
        return None

    async def cancel(self, name: str) -> None:
        if JOB_NAME.fullmatch(name):
            await self._request("POST", f"{name}:cancel", json={})


def gemini_http_client(api_key: str, *, timeout: float = 30) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=BASE_URL, headers={"x-goog-api-key": api_key}, timeout=timeout)
