import pytest

from src.model_capabilities import (
    DEFAULT_CONTEXT_TOKENS,
    DEFAULT_OUTPUT_TOKENS,
    INLINE_REQUEST_BUDGET_BYTES,
    MAX_BATCH_REQUESTS,
    WINDOW_MAX_CLIPS,
    WINDOW_OUTPUT_TOKEN_BUDGET,
    capabilities_from_metadata,
    documented_capabilities,
    fanout_concurrency,
    interactive_budget_for_model,
    normalize_provider,
    plan_batch_budget,
    plan_interactive_budget,
    split_model_name,
)


def test_provider_aliases_and_model_names_are_normalized():
    assert normalize_provider("google-gla") == "google"
    assert normalize_provider("Gemini") == "google"
    assert normalize_provider("anthropic") == "anthropic"
    assert split_model_name("google-gla:gemini-3-flash-preview") == ("google-gla", "gemini-3-flash-preview")
    assert split_model_name("ollama:gpt-oss:20b") == ("ollama", "gpt-oss:20b")
    assert split_model_name("missing-model") == ("missing-model", None)


def test_documented_family_limit_is_used_when_metadata_is_unavailable():
    capabilities = documented_capabilities("google", "gemini-3-flash-preview")
    assert capabilities.output_tokens == 65_536
    assert capabilities.context_tokens == DEFAULT_CONTEXT_TOKENS
    assert capabilities.source == "documented"


def test_unknown_model_falls_back_to_the_workload_budget():
    capabilities = documented_capabilities("openai", "unknown-model")
    assert capabilities.output_tokens == DEFAULT_OUTPUT_TOKENS == WINDOW_OUTPUT_TOKEN_BUDGET
    assert capabilities.source == "default"


@pytest.mark.parametrize("limit", [None, 0, -1, True, "65536", 1.5])
def test_metadata_limit_must_be_a_positive_integer(limit):
    with pytest.raises(ValueError, match="output token limit"):
        capabilities_from_metadata("google", "gemini-3-flash-preview", output_tokens=limit)


def test_metadata_context_limit_is_optional():
    capabilities = capabilities_from_metadata(
        "google", "gemini-3-flash-preview", output_tokens=32_000, context_tokens="wide",
    )
    assert capabilities.output_tokens == 32_000
    assert capabilities.context_tokens == DEFAULT_CONTEXT_TOKENS
    assert capabilities.source == "provider_metadata"


@pytest.mark.parametrize(("model_limit", "budget", "clips"), [(65_536, 8192, 5), (4096, 4096, 2), (1024, 1024, 1)])
def test_workload_budget_never_exceeds_the_model_limit(model_limit, budget, clips):
    capabilities = capabilities_from_metadata(
        "google", "gemini-3-flash-preview", output_tokens=model_limit,
    )
    planned = plan_batch_budget(capabilities)
    assert planned.output_tokens == budget
    assert planned.max_clips == clips
    assert planned.model_output_tokens == model_limit
    assert planned.inline_bytes == INLINE_REQUEST_BUDGET_BYTES
    assert planned.max_requests == MAX_BATCH_REQUESTS


def test_workload_budget_keeps_at_least_one_clip():
    capabilities = capabilities_from_metadata("google", "gemini-3", output_tokens=1)
    planned = plan_batch_budget(capabilities)
    assert planned.output_tokens == 1
    assert planned.max_clips == 1
    assert WINDOW_MAX_CLIPS == 5


def test_openrouter_documented_capabilities_use_routed_vendor_family():
    routed = documented_capabilities("openrouter", "anthropic/claude-sonnet-5.5")
    assert routed.provider == "openrouter"
    assert routed.output_tokens == 64_000
    assert routed.source == "documented"

    unknown = documented_capabilities("openrouter", "vendor/unknown-model")
    assert unknown.output_tokens == DEFAULT_OUTPUT_TOKENS
    assert unknown.source == "default"


def test_interactive_budget_caps_output_to_model_and_preserves_deadline():
    sonnet = interactive_budget_for_model(
        "claude-sonnet-5-5",
        workload_output_tokens=16_000,
        timeout_seconds=120,
        default_provider="anthropic",
    )
    assert sonnet.output_tokens == 16_000
    assert sonnet.model_output_tokens == 64_000
    assert sonnet.timeout_seconds == 120
    assert sonnet.source == "documented"

    older = interactive_budget_for_model(
        "claude-3-5-sonnet-20241022",
        workload_output_tokens=16_000,
        timeout_seconds=120,
        default_provider="anthropic",
    )
    assert older.output_tokens == 8_192
    assert older.timeout_seconds == 120

    tiny = plan_interactive_budget(
        capabilities_from_metadata("google", "gemini-3", output_tokens=512),
        workload_output_tokens=2048,
        timeout_seconds=40,
    )
    assert tiny.output_tokens == 512
    assert tiny.timeout_seconds == 40


def test_fanout_concurrency_bounds_local_ollama_without_slowing_hosted():
    assert fanout_concurrency("ollama:qwen3.8:27b", default_concurrency=3) == 2
    assert fanout_concurrency("google-gla:gemini-3-flash-preview", default_concurrency=3) == 3
    assert fanout_concurrency("openai:gpt-5-mini", default_concurrency=3) == 3
