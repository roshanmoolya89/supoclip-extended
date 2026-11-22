"""OpenRouter native Batch transport for independent transcript windows."""

import json
import logging
import time
from uuid import uuid4

import httpx

from ..ai import TranscriptAnalysis, build_transcript_system_prompt
from ..ai_batch import BatchError, BatchPending, pending_batch_job
from ..ai_output import collect_batch_outputs
from ..model_capabilities import capabilities_from_metadata, plan_batch_budget
from ..openai_batch import build_batch_jsonl, openai_results_from_output

logger = logging.getLogger(__name__)
BASE_URL = "https://openrouter.ai/api/v1/"
FINAL = {"completed", "failed", "expired", "cancelled"}


class OpenRouterBatchError(BatchError):
    """A safe error for the task page."""


class OpenRouterBatchPending(BatchPending):
    """The worker can release its slot and poll later."""


def build_payload(prompts: dict[str, str], system: str, model: str, budget, intent: str):
    custom_prompts = {f"{intent}_{index}": prompt for index, prompt in enumerate(prompts.values())}
    keys, jsonl = build_batch_jsonl(
        custom_prompts, system, TranscriptAnalysis.model_json_schema(), model, budget,
    )
    key_map = {custom: key for custom, key in zip(custom_prompts, prompts) if custom in keys}
    requests = [{"custom_id": row["custom_id"], "body": row["body"]}
                for row in (json.loads(line) for line in jsonl.splitlines())]
    # OpenRouter streams the body: the shared fields must precede requests.
    payload = {
        "endpoint": "/v1/responses", "model": model,
        "provider": {"allow_fallbacks": True, "require_parameters": True, "data_collection": "deny"},
        "requests": requests,
    }
    return payload, key_map


def collect_results(batch: dict, key_map: dict) -> tuple[dict, dict[str, int]]:
    lines = []
    for item in batch.get("results") or []:
        if isinstance(item, dict):
            lines.append(json.dumps(item))
    replies = ((key_map[custom], result) for custom, result in openai_results_from_output(
        ("\n".join(lines)).encode(), list(key_map)
    ))
    return collect_batch_outputs(list(key_map.values()), replies, TranscriptAnalysis)


async def _request(client, method: str, path: str, **kwargs) -> dict:
    response = await client.request(method, path, **kwargs)
    if response.status_code in {408, 429} or response.status_code >= 500:
        raise OpenRouterBatchPending()
    if response.status_code >= 400:
        raise OpenRouterBatchError(
            f"OpenRouter Batch returned HTTP {response.status_code}. Check model, billing, and Batch API access."
        )
    return response.json()


async def _find_batch(client, job: dict) -> dict | None:
    # List responses omit requests. Only a completed batch can be matched by
    # unique custom IDs, so ambiguous in-flight submissions remain pending.
    after = None
    first_key = next(iter(job["key_map"]))
    while True:
        params = {"limit": 100}
        if after:
            params["after"] = after
        page = await _request(client, "GET", "batches", params=params)
        for candidate in page.get("data") or []:
            if candidate.get("status") not in FINAL:
                continue
            batch = await _request(client, "GET", f"batches/{candidate['id']}")
            if any(item.get("custom_id") == first_key for item in batch.get("results") or []):
                return batch
        if not page.get("has_more") or not page.get("last_id"):
            return None
        after = page["last_id"]


async def _capabilities(client, model: str):
    data = (await _request(client, "GET", f"models/{model}/endpoints")).get("data") or {}
    endpoints = data.get("endpoints") or []
    eligible = [endpoint for endpoint in endpoints
                if "structured_outputs" in endpoint.get("supported_parameters", [])]
    limits = [endpoint.get("max_completion_tokens") for endpoint in eligible]
    if not eligible or any(type(limit) is not int or limit <= 0 for limit in limits):
        raise OpenRouterBatchError("Could not verify a structured-output limit for the selected OpenRouter model.")
    contexts = [endpoint.get("context_length") for endpoint in eligible]
    context = min(value for value in contexts if type(value) is int and value > 0) if any(
        type(value) is int and value > 0 for value in contexts
    ) else None
    return capabilities_from_metadata(
        "openrouter", model, output_tokens=min(limits), context_tokens=context,
    )


async def advance_openrouter_highlights(
    plan: dict, *, api_key: str, model: str, batch_id: str, window_key: str,
    clip_length: str, saved_windows: dict, persist, prompts: dict[str, str] | None = None,
) -> None:
    job = pending_batch_job(plan)
    if not api_key:
        raise OpenRouterBatchError("Configure the OpenRouter API key for this analysis batch and retry generation.")
    if job and (job["provider"] != "openrouter" or job["window_key"] != window_key or job["model"] != model):
        raise OpenRouterBatchError("The pending OpenRouter batch uses different analysis settings. Restore the previous settings and retry generation.")

    async with httpx.AsyncClient(base_url=BASE_URL, headers={"Authorization": f"Bearer {api_key}"}, timeout=30) as client:
        if not job:
            budget = plan_batch_budget(await _capabilities(client, model))
            payload, key_map = build_payload(
                prompts or {}, build_transcript_system_prompt(clip_length), model,
                budget, uuid4().hex[:20],
            )
            job = {
                "provider": "openrouter", "model": model, "name": None,
                "state": "submitting", "intent_at": time.time(), "created_at": time.time(),
                "window_key": window_key, "keys": list(key_map.values()), "key_map": key_map,
                "budget": budget.as_dict(), "max_output_tokens": budget.output_tokens,
            }
            await persist({"ai_batch": job})
            try:
                batch = await _request(client, "POST", "batches", json=payload)
            except OpenRouterBatchError:
                await persist({"ai_batch": None})
                raise
            except httpx.TransportError:
                raise OpenRouterBatchPending() from None
            name = batch.get("id")
            if name:
                await persist({"ai_batch": {**job, "name": name, "state": "submitted"}})
            raise OpenRouterBatchPending()

        try:
            batch = await _request(client, "GET", f"batches/{job['name']}") if job["name"] else await _find_batch(client, job)
        except httpx.TransportError:
            raise OpenRouterBatchPending() from None
        if batch is None:
            if time.time() - job["created_at"] < 49 * 3600:
                raise OpenRouterBatchPending()
            raise OpenRouterBatchError("Could not identify the earlier OpenRouter Batch submission. Check the original account before retrying.")
        if not job["name"]:
            job = {**job, "name": batch["id"], "state": "submitted"}
            await persist({"ai_batch": job})
        status = batch.get("status")
        if status not in FINAL or (status == "completed" and batch.get("results") is None):
            raise OpenRouterBatchPending()

        completed, failures = collect_results(batch, job["key_map"])
        await persist({"ai_batch": None, "analysis_windows": {**saved_windows, **completed},
                       "window_key": window_key, "openrouter_batch_last_result": {
                           "provider": "openrouter", "model": model, "name": batch["id"],
                           "state": status, "requested": len(job["keys"]), "saved": len(completed),
                           "failures": failures, "budget": job["budget"],
                       }})
        saved_windows.update(completed)
        if len(completed) != len(job["keys"]):
            raise OpenRouterBatchError(
                f"OpenRouter Batch returned incomplete results. Saved {len(completed)} of {len(job['keys'])} windows. Retry generation for the remainder."
            )


async def cancel_openrouter_highlights(job: dict, api_key: str) -> None:
    # OpenRouter currently has no cancel endpoint. Clearing the durable local
    # job stops further polling; the provider may still bill the accepted work.
    logger.info("OpenRouter Batch cancellation is not supported by the provider")
