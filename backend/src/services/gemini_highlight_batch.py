"""Advance one durable Gemini job inside the shared transcript retry flow."""

import json
import logging
import time
from uuid import uuid4

import httpx
from pydantic import ValidationError

from ..ai import TranscriptAnalysis, TranscriptSegment, build_transcript_system_prompt
from ..ai_batch import pending_batch_job
from ..ai_output import collect_batch_outputs
from ..gemini_batch import (
    GeminiBatchClient, GeminiBatchError, GeminiBatchHTTPError, GeminiBatchPending,
    batch_job_name, build_inline_batch, gemini_http_client, inline_results,
)
from ..model_capabilities import plan_batch_budget
from ..repositories.edit_transaction import TaskCancelled

logger = logging.getLogger(__name__)
GOOD_STATES = {"JOB_STATE_SUCCEEDED", "JOB_STATE_PARTIALLY_SUCCEEDED"}
FAILED_STATES = {"JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}


def _decode_json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _recover_legacy_analysis(content: str) -> TranscriptAnalysis | None:
    # Some complete legacy outputs wrapped the analysis in an array or each
    # candidate in a JSON string. Recover real objects, never timestamps alone.
    decoded = _decode_json(content)
    objects = decoded if isinstance(decoded, list) else [decoded]
    objects = [obj for item in objects if isinstance(obj := _decode_json(item), dict)]
    envelopes = [obj for obj in objects if isinstance(obj.get("most_relevant_segments"), list)]
    if not envelopes:
        return None

    candidates = [value for obj in envelopes for value in obj["most_relevant_segments"]]
    candidates.extend(obj for obj in objects if "start_time" in obj and "end_time" in obj)
    segments = {}
    for value in candidates:
        candidate = _decode_json(value)
        if not isinstance(candidate, dict):
            continue
        if "virality" in candidate:
            candidate = dict(candidate)
            virality = _decode_json(candidate.pop("virality"))
            if isinstance(virality, dict):
                candidate["virality"] = virality
        try:
            segment = TranscriptSegment.model_validate(candidate)
        except ValidationError:
            continue
        segments.setdefault((segment.start_time, segment.end_time), segment)
    if not segments:
        return None
    first = envelopes[0]
    topics = first.get("key_topics")
    return TranscriptAnalysis(
        most_relevant_segments=list(segments.values())[:5],
        summary=first.get("summary") if isinstance(first.get("summary"), str) else "",
        key_topics=[topic for topic in topics[:8] if isinstance(topic, str)] if isinstance(topics, list) else [],
    )


def collect_gemini_analyses(operation: dict, keys: list[str]) -> tuple[dict, dict[str, int]]:
    return collect_batch_outputs(
        keys, inline_results(operation, keys), TranscriptAnalysis, recover=_recover_legacy_analysis,
    )


async def advance_gemini_highlights(
    plan: dict, *, api_key: str, model: str, batch_id: str, window_key: str, clip_length: str,
    saved_windows: dict, persist, prompts: dict[str, str] | None = None,
) -> None:
    job = pending_batch_job(plan)
    if not api_key:
        raise GeminiBatchError("Configure the Gemini API key for this analysis batch and retry generation.")
    if job and job["provider"] != "google":
        raise GeminiBatchError("The pending batch uses a different provider. Restore the previous model and retry generation.")
    if job and (job["window_key"] != window_key or job["model"] != model):
        raise GeminiBatchError("The pending Gemini batch uses different analysis settings. Restore the previous settings and retry generation.")

    async with gemini_http_client(api_key) as http:
        client = GeminiBatchClient(http)
        if not job:
            try:
                capabilities = await client.capabilities(model)
            except GeminiBatchHTTPError as exc:
                raise GeminiBatchError(
                    f"Could not check the Gemini model's output limit (HTTP {exc.status}). "
                    "Check the model name and Google API access, then retry generation."
                ) from None
            except (httpx.TransportError, ValueError):
                raise GeminiBatchError(
                    "Could not verify the Gemini model's output limit. Retry generation to check it again."
                ) from None
            budget = plan_batch_budget(capabilities)
            keys, requests = build_inline_batch(
                prompts or {}, build_transcript_system_prompt(clip_length), TranscriptAnalysis.model_json_schema(),
                model, capabilities=capabilities, budget=budget,
            )
            job = {"provider": "google", "model": model,
                   "display_name": f"supoclip-{batch_id}-{uuid4().hex[:12]}", "name": None,
                   "state": "submitting", "intent_at": time.time(), "created_at": time.time(),
                   "window_key": window_key, "keys": keys, "budget": budget.as_dict(),
                   "max_output_tokens": budget.output_tokens}
            # Create is non-idempotent. Write the intent before making the paid request.
            await persist({"ai_batch": job, "gemini_batch": None})
            try:
                operation = await client.create(model, job["display_name"], requests)
            except GeminiBatchError:
                await persist({"ai_batch": None, "gemini_batch": None})
                raise
            except GeminiBatchHTTPError as exc:
                if 400 <= exc.status < 500 and exc.status != 408:
                    await persist({"ai_batch": None, "gemini_batch": None})
                    if exc.status == 429:
                        raise GeminiBatchError("Gemini Batch quota is exhausted. Retry generation when quota is available.") from None
                    raise GeminiBatchError(
                        f"Gemini Batch rejected the request (HTTP {exc.status}). Check billing and Batch API access for this Google project."
                    ) from None
                raise GeminiBatchPending() from None
            except (httpx.TransportError, ValueError):
                raise GeminiBatchPending() from None
            name = batch_job_name(operation)
            if name:
                try:
                    await persist({"ai_batch": {**job, "name": name, "state": "submitted"}, "gemini_batch": None})
                except TaskCancelled:
                    await _cancel_remote(client, name)
                    raise
            raise GeminiBatchPending()

        elapsed = time.time() - job["created_at"]
        try:
            operation = await client.get(job["name"]) if job["name"] else await client.find(job["display_name"])
        except GeminiBatchHTTPError as exc:
            if exc.status in {408, 429} or exc.status >= 500:
                if elapsed < 49 * 3600:
                    raise GeminiBatchPending() from None
            raise GeminiBatchError(
                f"Gemini Batch status is unavailable (HTTP {exc.status}). Verify the original Google project and retry generation."
            ) from None
        except (httpx.TransportError, ValueError):
            if elapsed < 49 * 3600:
                raise GeminiBatchPending() from None
            raise GeminiBatchError("Gemini Batch status has been unavailable for more than 48 hours. Retry generation to check the saved job.") from None

        if not operation:
            if elapsed < 600:
                raise GeminiBatchPending()
            raise GeminiBatchError("Could not confirm the earlier Gemini Batch submission. Retry generation to look for the same job again.")
        if not job["name"]:
            await persist({"ai_batch": {**job, "name": batch_job_name(operation), "state": "submitted"},
                           "gemini_batch": None})

        state = (operation.get("metadata") or {}).get("state") or operation.get("state")
        if isinstance(state, str) and state.startswith("BATCH_STATE_"):
            state = state.replace("BATCH_STATE_", "JOB_STATE_", 1)
        failed = state in FAILED_STATES or (operation.get("done") and operation.get("error") and state not in GOOD_STATES)
        if not failed and state not in GOOD_STATES and not (operation.get("done") and operation.get("response")):
            if elapsed < 49 * 3600:
                raise GeminiBatchPending()
            raise GeminiBatchError("Gemini Batch is still pending after 48 hours. Retry generation to check the saved job.")

        completed, failures = collect_gemini_analyses(operation, job["keys"])
        incomplete = len(job["keys"]) - len(completed)
        last_result = {
            "provider": job["provider"], "model": job["model"],
            "name": batch_job_name(operation) or job["name"], "state": state,
            "requested": len(job["keys"]), "saved": len(completed), "failures": failures,
        }
        if "budget" in job:
            last_result["budget"] = job["budget"]
        if "max_output_tokens" in job:
            last_result["max_output_tokens"] = job["max_output_tokens"]
        await persist({"ai_batch": None, "gemini_batch": None,
                       "analysis_windows": {**saved_windows, **completed},
                       "window_key": window_key, "gemini_batch_last_result": last_result})
        saved_windows.update(completed)
        if incomplete:
            logger.info("Gemini Batch saved %s of %s analysis windows (%s)", len(completed), len(job["keys"]), failures)
        if failed:
            reason = {"JOB_STATE_CANCELLED": "was cancelled", "JOB_STATE_EXPIRED": "expired"}.get(state, "failed")
            raise GeminiBatchError(f"Gemini Batch {reason}. Retry generation to submit the remaining windows.")
        if incomplete:
            raise GeminiBatchError(
                f"Gemini Batch returned incomplete results. Saved {len(completed)} of {len(job['keys'])} windows from this attempt. "
                "Retry generation for the remaining windows."
            )


async def _cancel_remote(client: GeminiBatchClient, name: str) -> None:
    try:
        await client.cancel(name)
    except (httpx.TransportError, GeminiBatchHTTPError, ValueError) as exc:
        logger.info("Gemini Batch cancellation could not be confirmed (%s)", type(exc).__name__)


async def cancel_gemini_highlights(job: dict, api_key: str) -> None:
    if not api_key:
        return
    try:
        async with gemini_http_client(api_key, timeout=5) as http:
            client = GeminiBatchClient(http)
            name = job.get("name")
            if not name:
                operation = await client.find(job["display_name"])
                name = batch_job_name(operation or {})
            if name:
                await _cancel_remote(client, name)
    except (httpx.TransportError, GeminiBatchHTTPError, ValueError) as exc:
        logger.info("Gemini Batch cancellation could not be confirmed (%s)", type(exc).__name__)
