"""Advance one durable OpenAI Batch job inside the shared transcript retry flow."""

import logging
import time
from itertools import chain
from uuid import uuid4

from openai import AsyncOpenAI

from ..ai import TranscriptAnalysis
from ..ai_batch import pending_batch_job
from ..ai_output import collect_batch_outputs
from ..openai_batch import (
    OpenAIBatchError,
    OpenAIBatchPending,
    build_batch_jsonl,
    openai_capabilities,
    openai_errors_from_output,
    openai_results_from_output,
)
from ..model_capabilities import plan_batch_budget
from ..repositories.edit_transaction import TaskCancelled

logger = logging.getLogger(__name__)
PENDING_STATUSES = {"validating", "in_progress", "finalizing"}


def collect_openai_analyses(
    output: bytes, keys: list[str], errors: bytes = b"",
) -> tuple[dict, dict[str, int]]:
    replies = chain(openai_results_from_output(output, keys), openai_errors_from_output(errors, keys))
    return collect_batch_outputs(keys, replies, TranscriptAnalysis)


async def advance_openai_highlights(
    plan: dict, *, api_key: str, model: str, batch_id: str, window_key: str, clip_length: str,
    saved_windows: dict, persist, prompts: dict[str, str] | None = None,
) -> None:
    from ..ai import build_transcript_system_prompt

    job = pending_batch_job(plan)
    if not api_key:
        raise OpenAIBatchError("Configure the OpenAI API key for this analysis batch and retry generation.")
    if job and job["provider"] != "openai":
        raise OpenAIBatchError("The pending batch uses a different provider. Restore the previous model and retry generation.")
    if job and (job["window_key"] != window_key or job["model"] != model):
        raise OpenAIBatchError("The pending OpenAI batch uses different analysis settings. Restore the previous settings and retry generation.")

    client = AsyncOpenAI(api_key=api_key)
    try:
        if not job:
            capabilities = openai_capabilities(model)
            budget = plan_batch_budget(capabilities)
            keys, jsonl = build_batch_jsonl(
                prompts or {}, build_transcript_system_prompt(clip_length),
                TranscriptAnalysis.model_json_schema(), model, budget,
            )
            job = {
                "provider": "openai", "model": model,
                "display_name": f"supoclip-{batch_id}-{uuid4().hex[:12]}",
                "name": None, "input_file_id": None, "output_file_id": None,
                "state": "submitting", "intent_at": time.time(), "created_at": time.time(),
                "window_key": window_key, "keys": keys, "budget": budget.as_dict(),
                "max_output_tokens": budget.output_tokens,
            }
            await persist({"ai_batch": job})
            try:
                uploaded = await client.files.create(
                    file=("supoclip-batch.jsonl", jsonl),
                    purpose="batch",
                )
                job = {**job, "input_file_id": uploaded.id}
                await persist({"ai_batch": job})
                created = await client.batches.create(
                    input_file_id=uploaded.id,
                    endpoint="/v1/responses",
                    completion_window="24h",
                    metadata={"supoclip_batch": job["display_name"], "supoclip_window_key": window_key},
                )
            except Exception as exc:
                if isinstance(exc, (TimeoutError, ConnectionError)):
                    raise OpenAIBatchPending()
                status = getattr(exc, "status_code", None)
                if status == 429:
                    await persist({"ai_batch": None})
                    raise OpenAIBatchError("OpenAI Batch quota is exhausted. Retry generation when quota is available.")
                if status is not None and 400 <= status < 500:
                    await persist({"ai_batch": None})
                    raise OpenAIBatchError(
                        f"OpenAI Batch rejected the request (HTTP {status}). Check billing and Batch API access."
                    )
                raise OpenAIBatchPending()
            name = getattr(created, "id", None)
            if name:
                try:
                    await persist({"ai_batch": {**job, "name": name, "state": "submitted"}})
                except TaskCancelled:
                    await _cancel_remote(client, name)
                    raise
            raise OpenAIBatchPending()

        elapsed = time.time() - job["created_at"]
        batch = await client.batches.retrieve(job["name"]) if job["name"] else await _find_batch(client, job)
        if batch is None:
            if elapsed < 600:
                raise OpenAIBatchPending()
            raise OpenAIBatchError("Could not confirm the earlier OpenAI Batch submission. Retry generation to look for the same job again.")
        if not job["name"]:
            await persist({"ai_batch": {**job, "name": batch.id, "state": "submitted"}})

        status = getattr(batch, "status", None)
        if status in PENDING_STATUSES or status in (None, "cancelling"):
            if elapsed < 49 * 3600:
                raise OpenAIBatchPending()
            raise OpenAIBatchError("OpenAI Batch is still pending after 48 hours. Retry generation to check the saved job.")

        if status in {"failed", "cancelled", "expired", "canceled"}:
            await persist({"ai_batch": None, "analysis_windows": saved_windows,
                           "window_key": window_key})
            reason = {"cancelled": "was cancelled", "canceled": "was cancelled",
                      "expired": "expired"}.get(status, "failed")
            raise OpenAIBatchError(f"OpenAI Batch {reason}. Retry generation to submit the remaining windows.")
        if status != "completed":
            raise OpenAIBatchPending()

        output_file_id = getattr(batch, "output_file_id", None)
        error_file_id = getattr(batch, "error_file_id", None)
        if not output_file_id and not error_file_id:
            await persist({"ai_batch": None, "analysis_windows": saved_windows,
                           "window_key": window_key})
            raise OpenAIBatchError("OpenAI Batch completed without an output file.")
        async def read_file(file_id: str | None) -> bytes:
            if not file_id:
                return b""
            content = await client.files.content(file_id)
            return content.content if hasattr(content, "content") else bytes(content)

        output = await read_file(output_file_id)
        errors = await read_file(error_file_id)
        completed, failures = collect_openai_analyses(output, job["keys"], errors)
        incomplete = len(job["keys"]) - len(completed)
        last_result = {
            "provider": "openai", "model": job["model"], "name": job["name"],
            "state": status, "requested": len(job["keys"]),
            "saved": len(completed), "failures": failures,
            "budget": job["budget"], "max_output_tokens": job["max_output_tokens"],
        }
        await persist({"ai_batch": None, "analysis_windows": {**saved_windows, **completed},
                       "window_key": window_key, "openai_batch_last_result": last_result})
        saved_windows.update(completed)
        if incomplete:
            raise OpenAIBatchError(
                f"OpenAI Batch returned incomplete results. Saved {len(completed)} of {len(job['keys'])} windows from this attempt. "
                "Retry generation for the remaining windows."
            )
    finally:
        await client.close()


async def _find_batch(client: AsyncOpenAI, job: dict):
    page = await client.batches.list(limit=100)
    while True:
        for batch in getattr(page, "data", []):
            metadata = getattr(batch, "metadata", None) or {}
            if metadata.get("supoclip_batch") == job["display_name"]:
                return batch
        if not getattr(page, "has_next_page", lambda: False)():
            break
        page = await page.get_next_page()
    return None


async def _cancel_remote(client: AsyncOpenAI, name: str) -> None:
    try:
        await client.batches.cancel(name)
    except Exception as exc:
        logger.info("OpenAI Batch cancellation could not be confirmed (%s)", type(exc).__name__)


async def cancel_openai_highlights(job: dict, api_key: str) -> None:
    if not api_key:
        return
    client = AsyncOpenAI(api_key=api_key)
    try:
        name = job.get("name")
        if name:
            await _cancel_remote(client, name)
        else:
            batch = await _find_batch(client, job)
            if batch is not None:
                await _cancel_remote(client, batch.id)
    finally:
        await client.close()
