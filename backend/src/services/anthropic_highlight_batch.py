"""Durable Claude Message Batches for independent transcript windows."""

import logging
import time
from uuid import uuid4

import anthropic

from ..ai import TranscriptAnalysis, build_transcript_system_prompt
from ..ai_batch import BatchError, BatchPending, pending_batch_job
from ..ai_output import OutputFailure, collect_batch_outputs, completion_failure
from ..model_capabilities import documented_capabilities, plan_batch_budget
from ..repositories.edit_transaction import TaskCancelled

logger = logging.getLogger(__name__)


class AnthropicBatchError(BatchError):
    """A safe error for the task page."""


class AnthropicBatchPending(BatchPending):
    """The worker can release its slot and poll later."""


def build_requests(prompts: dict[str, str], system: str, model: str, budget, intent: str):
    schema = anthropic.transform_schema(TranscriptAnalysis)
    system += f"\n\nReturn at most {budget.max_clips} clip candidates. Keep explanations brief."
    requests = []
    key_map = {}
    size = 0
    for index, (key, prompt) in enumerate(prompts.items()):
        if len(requests) >= budget.max_requests:
            break
        custom_id = f"{intent}_{index}"
        item = {
            "custom_id": custom_id,
            "params": {
                "model": model,
                "max_tokens": budget.output_tokens,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
                "output_config": {"format": {"type": "json_schema", "schema": schema}},
            },
        }
        size += len(str(item).encode())
        if size > budget.inline_bytes:
            break
        requests.append(item)
        key_map[custom_id] = key
    if not requests:
        raise AnthropicBatchError("A transcript window exceeds the Claude Batch request limit.")
    return requests, key_map


async def _results(client, name: str, key_map: dict) -> list[tuple[str, str | OutputFailure]]:
    replies = []
    stream = await client.messages.batches.results(name)
    async for item in stream:
        key = key_map.get(item.custom_id)
        if key is None:
            continue
        result = item.result
        if result.type != "succeeded":
            replies.append((key, OutputFailure.PROVIDER_ERROR))
            continue
        message = result.message
        if failure := completion_failure(message.stop_reason):
            replies.append((key, failure))
        else:
            content = "".join(block.text for block in message.content if block.type == "text")
            replies.append((key, content or OutputFailure.EMPTY))
    return replies


async def _find_batch(client, job: dict):
    # Message Batches have no metadata/search field. Unique custom IDs identify
    # an ended batch; an in-flight ambiguous create stays pending until then.
    first_key = next(iter(job["key_map"]))
    async for candidate in client.messages.batches.list(limit=100):
        if candidate.processing_status != "ended":
            continue
        try:
            stream = await client.messages.batches.results(candidate.id)
            async for result in stream:
                if result.custom_id == first_key:
                    return candidate
        except anthropic.APIError:
            continue
    return None


async def advance_anthropic_highlights(
    plan: dict, *, api_key: str, model: str, batch_id: str, window_key: str,
    clip_length: str, saved_windows: dict, persist, prompts: dict[str, str] | None = None,
) -> None:
    job = pending_batch_job(plan)
    if not api_key:
        raise AnthropicBatchError("Configure the Anthropic API key for this analysis batch and retry generation.")
    if job and (job["provider"] != "anthropic" or job["window_key"] != window_key or job["model"] != model):
        raise AnthropicBatchError("The pending Claude batch uses different analysis settings. Restore the previous settings and retry generation.")

    client = anthropic.AsyncAnthropic(api_key=api_key)
    try:
        if not job:
            budget = plan_batch_budget(documented_capabilities("anthropic", model))
            intent = uuid4().hex[:20]
            requests, key_map = build_requests(
                prompts or {}, build_transcript_system_prompt(clip_length), model, budget, intent,
            )
            job = {
                "provider": "anthropic", "model": model, "name": None,
                "state": "submitting", "intent_at": time.time(), "created_at": time.time(),
                "window_key": window_key, "keys": list(key_map.values()), "key_map": key_map,
                "budget": budget.as_dict(), "max_output_tokens": budget.output_tokens,
            }
            await persist({"ai_batch": job})
            try:
                batch = await client.messages.batches.create(requests=requests)
            except anthropic.APIStatusError as exc:
                if 400 <= exc.status_code < 500 and exc.status_code not in {408, 429}:
                    await persist({"ai_batch": None})
                    raise AnthropicBatchError(f"Claude Batch rejected the request (HTTP {exc.status_code}). Check model, billing, and Batch API access.") from None
                raise AnthropicBatchPending() from None
            except (anthropic.APIConnectionError, TimeoutError):
                raise AnthropicBatchPending() from None
            try:
                await persist({"ai_batch": {**job, "name": batch.id, "state": "submitted"}})
            except TaskCancelled:
                await client.messages.batches.cancel(batch.id)
                raise
            raise AnthropicBatchPending()

        try:
            batch = (await client.messages.batches.retrieve(job["name"])) if job["name"] else await _find_batch(client, job)
        except anthropic.APIError:
            raise AnthropicBatchPending() from None
        if batch is None:
            if time.time() - job["created_at"] < 49 * 3600:
                raise AnthropicBatchPending()
            raise AnthropicBatchError("Could not identify the earlier Claude Batch submission. Check the original workspace before retrying.")
        if not job["name"]:
            job = {**job, "name": batch.id, "state": "submitted"}
            await persist({"ai_batch": job})
        if batch.processing_status != "ended":
            raise AnthropicBatchPending()

        replies = await _results(client, batch.id, job["key_map"])
        completed, failures = collect_batch_outputs(job["keys"], replies, TranscriptAnalysis)
        await persist({"ai_batch": None, "analysis_windows": {**saved_windows, **completed},
                       "window_key": window_key, "anthropic_batch_last_result": {
                           "provider": "anthropic", "model": model, "name": batch.id,
                           "state": "ended", "requested": len(job["keys"]),
                           "saved": len(completed), "failures": failures, "budget": job["budget"],
                       }})
        saved_windows.update(completed)
        if len(completed) != len(job["keys"]):
            raise AnthropicBatchError(
                f"Claude Batch returned incomplete results. Saved {len(completed)} of {len(job['keys'])} windows. Retry generation for the remainder."
            )
    finally:
        await client.close()


async def cancel_anthropic_highlights(job: dict, api_key: str) -> None:
    if not api_key:
        return
    client = anthropic.AsyncAnthropic(api_key=api_key)
    try:
        name = job.get("name")
        if not name:
            batch = await _find_batch(client, job)
            name = batch.id if batch else None
        if name:
            await client.messages.batches.cancel(name)
    except anthropic.APIError as exc:
        logger.info("Claude Batch cancellation could not be confirmed (%s)", type(exc).__name__)
    finally:
        await client.close()
