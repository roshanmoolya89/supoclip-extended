"""Validate model completion before using typed replies or checkpointing batch items."""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError
from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelResponse

T = TypeVar("T", bound=BaseModel)


class OutputFailure(StrEnum):
    OUTPUT_LIMIT = "output_limit"
    REFUSAL = "refusal"
    UNFINISHED = "unfinished_output"
    EMPTY = "empty_output"
    INVALID = "invalid_output"
    PROVIDER_ERROR = "provider_error"
    MISSING = "missing_output"
    DUPLICATE = "duplicate_output"


class ModelOutputError(ValueError):
    """A safe error that omits request and response content."""

    def __init__(self, failure: OutputFailure):
        self.failure = failure
        message = {
            OutputFailure.OUTPUT_LIMIT: "The AI response reached its output limit before it finished.",
            OutputFailure.REFUSAL: "The AI declined the request.",
            OutputFailure.UNFINISHED: "The AI did not finish its response.",
            OutputFailure.EMPTY: "The AI returned an empty response.",
            OutputFailure.INVALID: "The AI response did not match the expected format.",
        }.get(failure, "The AI returned no usable response.")
        super().__init__(message)


def completion_failure(reason: object, *, allow_tool_call: bool = False) -> OutputFailure | None:
    """Handle SDK-normalized and raw provider completion markers."""
    if reason is None:
        return None
    if not isinstance(reason, str):
        return OutputFailure.UNFINISHED
    reason = reason.lower()
    if reason in {"stop", "end_turn", "stop_sequence", "completed"}:
        return None
    if allow_tool_call and reason in {"tool_call", "tool_use", "tool_calls"}:
        return None
    if reason in {"length", "max_tokens", "max_output_tokens", "model_context_window_exceeded"}:
        return OutputFailure.OUTPUT_LIMIT
    if reason in {
        "refusal", "content_filter", "safety", "recitation", "blocklist", "prohibited_content",
        "spii", "image_safety", "image_prohibited_content",
    }:
        return OutputFailure.REFUSAL
    return OutputFailure.UNFINISHED


def require_model_completion(reason: object, *, allow_tool_call: bool = False) -> None:
    if failure := completion_failure(reason, allow_tool_call=allow_tool_call):
        raise ModelOutputError(failure)


async def run_validated_agent(agent: Agent, prompt: str) -> Any:
    """Keep the agent's schema repair and check completion before returning its output."""
    with capture_run_messages() as messages:
        try:
            result = await agent.run(prompt)
        except UnexpectedModelBehavior as error:
            response = next((msg for msg in reversed(messages) if isinstance(msg, ModelResponse)), None)
            if response is not None:
                failure = completion_failure(response.finish_reason, allow_tool_call=True) or OutputFailure.INVALID
                raise ModelOutputError(failure) from None
            if error.body is not None:
                raise ModelOutputError(OutputFailure.INVALID) from None
            raise
    response = getattr(result, "response", None)
    require_model_completion(getattr(response, "finish_reason", None), allow_tool_call=True)
    return result


def validate_json_output(content: object, schema: type[T]) -> T:
    if not isinstance(content, str):
        raise ModelOutputError(OutputFailure.INVALID)
    if not content.strip():
        raise ModelOutputError(OutputFailure.EMPTY)
    try:
        return schema.model_validate_json(content)
    except ValidationError:
        raise ModelOutputError(OutputFailure.INVALID) from None


def collect_batch_outputs(
    keys: Sequence[str],
    replies: Iterable[tuple[str, str | OutputFailure]],
    schema: type[T],
    *,
    recover: Callable[[str], T | None] | None = None,
) -> tuple[dict[str, dict], dict[str, int]]:
    """Accept one schema-valid reply per requested ID and record safe failure counts."""
    by_key: dict[str, str | OutputFailure] = {}
    requested = set(keys)
    for key, reply in replies:
        if key in requested:
            by_key[key] = OutputFailure.DUPLICATE if key in by_key else reply

    completed = {}
    failures = Counter()
    for key in keys:
        reply = by_key.get(key, OutputFailure.MISSING)
        if isinstance(reply, OutputFailure):
            failures[reply.value] += 1
            continue
        try:
            output = validate_json_output(reply, schema)
        except ModelOutputError as error:
            output = recover(reply) if recover and error.failure == OutputFailure.INVALID else None
            if output is None:
                failures[error.failure.value] += 1
                continue
        completed[key] = output.model_dump()
    return completed, dict(failures)
