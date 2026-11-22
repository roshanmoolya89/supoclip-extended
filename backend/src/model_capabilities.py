"""Model limits and workload budgets for batch analysis.

A workload budget is what SupoClip chooses to ask for in one request. A model
capability is what the selected model can actually produce. They are planned
separately: a smaller model lowers the request instead of failing it, and a
larger model never raises spend on its own.

Provider metadata wins when the provider exposes it. Documented family limits
cover providers that do not publish a per-model metadata endpoint yet. Anything
unknown falls back to the workload budget, which is always safe to request.
"""

from dataclasses import dataclass

DEFAULT_OUTPUT_TOKENS = 8192
DEFAULT_CONTEXT_TOKENS = 131_072

# Workload budgets, not model limits. One transcript window asks for at most
# this much output, this many clips, and this many serialized bytes.
WINDOW_OUTPUT_TOKEN_BUDGET = 8192
WINDOW_MAX_CLIPS = 5
INLINE_REQUEST_BUDGET_BYTES = 1_800_000
MAX_BATCH_REQUESTS = 50_000

# Conservative, publicly documented output limits for families whose provider
# has no per-model metadata endpoint in this app yet. Extend when an adapter
# starts using the family. Values are intentionally lower than the published
# maximum so a request never assumes more room than the model guarantees.
_DOCUMENTED_OUTPUT_TOKENS: tuple[tuple[str, tuple[str, ...], int], ...] = (
    ("google", ("gemini-2.5", "gemini-3"), 65_536),
    ("google", ("gemini-2.0", "gemini-1.5"), 8_192),
    ("anthropic", ("claude-sonnet", "claude-haiku", "claude-opus"), 64_000),
    ("anthropic", ("claude-3-5", "claude-3-7"), 8_192),
    ("openai", ("gpt-5", "gpt-4.1", "o3", "o4"), 32_768),
    ("openai", ("gpt-4o",), 16_384),
)

_GOOGLE_ALIASES = frozenset({"google", "google-gla", "gemini"})


def normalize_provider(provider: str | None) -> str:
    """Return the batch adapter name for a provider alias."""
    name = (provider or "").strip().lower()
    return "google" if name in _GOOGLE_ALIASES else name


def split_model_name(model_name: str) -> tuple[str, str | None]:
    """Split ``provider:model`` without depending on the agent module."""
    if ":" not in model_name:
        return model_name.strip().lower(), None
    provider, model = model_name.split(":", 1)
    return provider.strip().lower(), model.strip() or None


@dataclass(frozen=True)
class ModelCapabilities:
    provider: str
    model: str
    output_tokens: int
    context_tokens: int
    # provider_metadata | documented | default
    source: str

    def as_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "output_tokens": self.output_tokens,
            "context_tokens": self.context_tokens,
            "source": self.source,
        }


@dataclass(frozen=True)
class BatchBudget:
    """The part of a model's capability that one workload request may use."""

    output_tokens: int
    max_clips: int
    inline_bytes: int
    max_requests: int
    model_output_tokens: int

    def as_dict(self) -> dict:
        return {
            "output_tokens": self.output_tokens,
            "max_clips": self.max_clips,
            "inline_bytes": self.inline_bytes,
            "max_requests": self.max_requests,
            "model_output_tokens": self.model_output_tokens,
        }


@dataclass(frozen=True)
class InteractiveBudget:
    """Model-aware output cap for a short interactive call, keeping its deadline."""

    output_tokens: int
    model_output_tokens: int
    timeout_seconds: float | None = None
    source: str = "default"

    def as_dict(self) -> dict:
        return {
            "output_tokens": self.output_tokens,
            "model_output_tokens": self.model_output_tokens,
            "timeout_seconds": self.timeout_seconds,
            "source": self.source,
        }


def documented_capabilities(provider: str, model: str) -> ModelCapabilities:
    """Use a published family limit, or the safe default when none applies."""
    provider = normalize_provider(provider)
    model_lower = (model or "").strip().lower()
    if provider == "openrouter" and "/" in model_lower:
        vendor, submodel = model_lower.split("/", 1)
        routed = documented_capabilities(vendor, submodel)
        if routed.source == "documented":
            return ModelCapabilities(
                provider, model, routed.output_tokens, routed.context_tokens, "documented",
            )
    for family_provider, prefixes, output_tokens in _DOCUMENTED_OUTPUT_TOKENS:
        if provider == family_provider and model_lower.startswith(prefixes):
            return ModelCapabilities(
                provider, model, output_tokens, DEFAULT_CONTEXT_TOKENS, "documented",
            )
    return ModelCapabilities(
        provider, model, DEFAULT_OUTPUT_TOKENS, DEFAULT_CONTEXT_TOKENS, "default",
    )


def capabilities_from_metadata(
    provider: str,
    model: str,
    *,
    output_tokens: object,
    context_tokens: object = None,
) -> ModelCapabilities:
    """Validate provider metadata; never trust a boolean or a non-positive limit."""
    if type(output_tokens) is not int or output_tokens <= 0:
        raise ValueError("Provider model metadata is missing a valid output token limit")
    context = context_tokens if type(context_tokens) is int and context_tokens > 0 else DEFAULT_CONTEXT_TOKENS
    return ModelCapabilities(
        normalize_provider(provider), model, output_tokens, context, "provider_metadata",
    )


def plan_batch_budget(
    capabilities: ModelCapabilities,
    *,
    workload_output_tokens: int = WINDOW_OUTPUT_TOKEN_BUDGET,
    workload_max_clips: int = WINDOW_MAX_CLIPS,
    inline_bytes: int = INLINE_REQUEST_BUDGET_BYTES,
    max_requests: int = MAX_BATCH_REQUESTS,
) -> BatchBudget:
    """Shrink the workload budget to the model, never past it."""
    output_tokens = max(1, min(workload_output_tokens, capabilities.output_tokens))
    # Ask for fewer complete clips when the model has less room for the JSON.
    max_clips = max(1, workload_max_clips * output_tokens // workload_output_tokens)
    return BatchBudget(
        output_tokens=output_tokens,
        max_clips=max_clips,
        inline_bytes=inline_bytes,
        max_requests=max_requests,
        model_output_tokens=capabilities.output_tokens,
    )


def plan_interactive_budget(
    capabilities: ModelCapabilities,
    *,
    workload_output_tokens: int,
    timeout_seconds: float | None = None,
) -> InteractiveBudget:
    """Cap an interactive call's output tokens to the model without changing its deadline."""
    output_tokens = max(1, min(workload_output_tokens, capabilities.output_tokens))
    return InteractiveBudget(
        output_tokens=output_tokens,
        model_output_tokens=capabilities.output_tokens,
        timeout_seconds=timeout_seconds,
        source=capabilities.source,
    )


def interactive_budget_for_model(
    model_name: str,
    *,
    workload_output_tokens: int,
    timeout_seconds: float | None = None,
    default_provider: str | None = None,
) -> InteractiveBudget:
    """Resolve documented limits with zero network latency and cap output tokens."""
    provider, model = split_model_name(model_name)
    if model is None:
        provider, model = normalize_provider(default_provider), provider
    else:
        provider = normalize_provider(provider)
    capabilities = documented_capabilities(provider, model)
    return plan_interactive_budget(
        capabilities,
        workload_output_tokens=workload_output_tokens,
        timeout_seconds=timeout_seconds,
    )


def fanout_concurrency(
    model_name: str,
    *,
    default_concurrency: int = 3,
    local_concurrency: int = 2,
) -> int:
    """Keep independent local fan-out bounded without slowing hosted models."""
    provider, _ = split_model_name(model_name)
    if normalize_provider(provider) == "ollama":
        return max(1, min(default_concurrency, local_concurrency))
    return max(1, default_concurrency)
