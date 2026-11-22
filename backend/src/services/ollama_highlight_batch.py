"""Checkpointed local analysis queue for Ollama transcript windows."""

import asyncio
import time

import httpx

from ..ai import TranscriptAnalysis, build_transcript_system_prompt
from ..ai_batch import BatchError, BatchPending, pending_batch_job
from ..ai_output import OutputFailure, collect_batch_outputs, completion_failure
from ..model_capabilities import documented_capabilities, plan_batch_budget

WINDOWS_PER_TICK = 2


class OllamaBatchError(BatchError):
    """A safe error for the task page."""


class OllamaBatchPending(BatchPending):
    """More local windows remain for a later worker tick."""


def api_root(base_url: str) -> str:
    return base_url.rstrip("/").removesuffix("/v1") + "/"


async def _analyze(client: httpx.AsyncClient, key: str, prompt: str, *, model: str, system: str, budget):
    try:
        response = await client.post("api/generate", json={
            "model": model, "prompt": prompt, "system": system, "stream": False,
            "format": TranscriptAnalysis.model_json_schema(),
            "options": {"num_predict": budget.output_tokens},
        })
        response.raise_for_status()
        body = response.json()
        if not body.get("done", False):
            return key, OutputFailure.UNFINISHED
        failure = completion_failure(body.get("done_reason"))
        if failure:
            return key, failure
        return key, body.get("response") or OutputFailure.EMPTY
    except (httpx.HTTPError, ValueError):
        return key, OutputFailure.PROVIDER_ERROR


async def advance_ollama_highlights(
    plan: dict, *, base_url: str, model: str, batch_id: str, window_key: str,
    clip_length: str, saved_windows: dict, persist, prompts: dict[str, str] | None = None,
) -> None:
    job = pending_batch_job(plan)
    if job and (job["provider"] != "ollama" or job["window_key"] != window_key or job["model"] != model):
        raise OllamaBatchError("The pending Ollama queue uses different analysis settings. Restore the previous settings and retry generation.")
    if not job:
        if not prompts:
            raise OllamaBatchError("No transcript windows were available for local analysis.")
        budget = plan_batch_budget(documented_capabilities("ollama", model))
        job = {
            "provider": "ollama", "model": model, "state": "processing",
            "name": None, "created_at": time.time(), "intent_at": time.time(),
            "window_key": window_key, "keys": list(prompts), "prompts": prompts,
            "budget": budget.as_dict(), "max_output_tokens": budget.output_tokens,
            "clip_length": clip_length,
        }
        await persist({"ai_batch": job})

    budget = plan_batch_budget(documented_capabilities("ollama", model))
    remaining = [key for key in job["keys"] if key not in saved_windows]
    if not remaining:
        await persist({"ai_batch": None})
        return
    selected = remaining[:WINDOWS_PER_TICK]
    system = build_transcript_system_prompt(job["clip_length"])
    system += f"\n\nReturn at most {budget.max_clips} clip candidates."
    async with httpx.AsyncClient(base_url=api_root(base_url), timeout=180) as client:
        replies = await asyncio.gather(*(
            _analyze(client, key, job["prompts"][key], model=model, system=system, budget=budget)
            for key in selected
        ))
    completed, failures = collect_batch_outputs(selected, replies, TranscriptAnalysis)
    saved_windows.update(completed)
    await persist({"analysis_windows": dict(saved_windows), "window_key": window_key})
    if failures:
        await persist({"ai_batch": None, "ollama_batch_last_result": {
            "provider": "ollama", "model": model, "requested": len(selected),
            "saved": len(completed), "failures": failures, "budget": job["budget"],
        }})
        raise OllamaBatchError("Ollama returned incomplete results. Saved valid windows; retry generation for the remainder.")
    if len(remaining) > len(selected):
        raise OllamaBatchPending()
    await persist({"ai_batch": None, "ollama_batch_last_result": {
        "provider": "ollama", "model": model, "requested": len(job["keys"]),
        "saved": len(job["keys"]), "failures": {}, "budget": job["budget"],
    }})


async def cancel_ollama_highlights(job: dict) -> None:
    # The current HTTP call ends when its worker is cancelled. Future calls are
    # prevented by clearing the durable job in the normal task cancellation path.
    return
