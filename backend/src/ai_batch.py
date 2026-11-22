"""Provider-aware durable batch analysis jobs.

A batch job records its provider, model, planned budget, and submission intent
in the batch plan before the paid request. A worker restart resumes that same
job instead of submitting a second one. Provider selection stays explicit and
is rejected before planning when no adapter or matching credential is configured.

Jobs written before this module existed live under ``gemini_batch``. Both keys
are read, and a resumed job is written back under the neutral ``ai_batch`` key.
"""

import logging

from .model_capabilities import normalize_provider, split_model_name

logger = logging.getLogger(__name__)

SUPPORTED_BATCH_PROVIDERS = frozenset({"google", "openai", "anthropic", "openrouter", "ollama"})
AI_BATCH_ENV = "AI_BATCH_PROVIDER"


class BatchPending(Exception):
    """The worker can release its slot and check the batch again later."""


class BatchError(ValueError):
    """A safe, actionable batch error for the task page."""


class BatchConfigurationError(BatchError):
    """A safe, actionable batch configuration error for the task page."""


def resolve_batch_provider(config) -> str | None:
    """Return the explicitly enabled adapter, or None for interactive analysis.

    ``AI_BATCH_PROVIDER`` wins when set. Without it, the legacy
    ``YOUTUBE_GEMINI_BATCH_ANALYSIS`` flag keeps enabling Gemini for Google
    models. The adapter must match the model family in ``LLM`` so a saved
    analysis window is always attributed to the model that produced it.
    """
    llm_provider, llm_model = split_model_name(config.llm)
    llm_provider = normalize_provider(llm_provider)
    explicit = getattr(config, "ai_batch_provider", None)

    if explicit:
        provider = normalize_provider(explicit)
        if provider not in SUPPORTED_BATCH_PROVIDERS:
            raise BatchConfigurationError(
                f"{AI_BATCH_ENV}={explicit} has no batch adapter. "
                "Use google, openai, anthropic, openrouter, or ollama, or leave it empty for interactive analysis."
            )
        if provider != llm_provider:
            raise BatchConfigurationError(
                f"{AI_BATCH_ENV}={explicit} must match the provider in LLM "
                f"({config.llm}). Choose a matching model or clear the batch provider."
            )
        if not llm_model:
            raise BatchConfigurationError("The selected LLM is missing a model name for batch analysis.")
        return provider

    if getattr(config, "youtube_gemini_batch_analysis", False) and llm_provider == "google" and llm_model:
        return "google"
    return None


def _normalize_job(job: dict) -> dict:
    provider = normalize_provider(job.get("provider") or "google")
    state = job.get("state") or ("submitted" if job.get("name") else "submitting")
    return {**job, "provider": provider, "state": state}


def pending_batch_job(plan: dict | None) -> dict | None:
    """Read a provider-neutral job, falling back to a legacy Gemini checkpoint."""
    plan = plan or {}
    job = plan.get("ai_batch")
    if isinstance(job, dict):
        return _normalize_job(job)
    legacy = plan.get("gemini_batch")
    if isinstance(legacy, dict):
        return _normalize_job({**legacy, "provider": "google"})
    return None


def has_pending_batch(plan: dict | None) -> bool:
    return pending_batch_job(plan) is not None


async def advance_highlight_batch(
    plan: dict,
    *,
    config,
    batch_id: str,
    window_key: str,
    clip_length: str,
    saved_windows: dict,
    persist,
    prompts: dict[str, str] | None = None,
) -> None:
    """Advance the saved job, or submit a new one for the enabled adapter."""
    job = pending_batch_job(plan)
    provider = job["provider"] if job else resolve_batch_provider(config)
    if provider is None:
        raise BatchConfigurationError("Batch analysis is not enabled for the configured model.")
    if provider not in SUPPORTED_BATCH_PROVIDERS:
        raise BatchConfigurationError(f"No batch adapter is available for provider '{provider}'.")

    if provider == "google":
        # Imported lazily: the adapter imports this module for job helpers.
        from .services.gemini_highlight_batch import advance_gemini_highlights

        model = job["model"] if job else split_model_name(config.llm)[1]
        await advance_gemini_highlights(
            plan,
            api_key=config.google_api_key,
            model=model,
            batch_id=batch_id,
            window_key=window_key,
            clip_length=clip_length,
            saved_windows=saved_windows,
            persist=persist,
            prompts=prompts,
        )
        return
    if provider == "openai":
        from .services.openai_highlight_batch import advance_openai_highlights

        model = job["model"] if job else split_model_name(config.llm)[1]
        await advance_openai_highlights(
            plan,
            api_key=config.openai_api_key,
            model=model,
            batch_id=batch_id,
            window_key=window_key,
            clip_length=clip_length,
            saved_windows=saved_windows,
            persist=persist,
            prompts=prompts,
        )
        return
    if provider == "anthropic":
        from .services.anthropic_highlight_batch import advance_anthropic_highlights

        model = job["model"] if job else split_model_name(config.llm)[1]
        await advance_anthropic_highlights(
            plan, api_key=config.anthropic_api_key, model=model,
            batch_id=batch_id, window_key=window_key, clip_length=clip_length,
            saved_windows=saved_windows, persist=persist, prompts=prompts,
        )
        return
    if provider == "openrouter":
        from .services.openrouter_highlight_batch import advance_openrouter_highlights

        model = job["model"] if job else split_model_name(config.llm)[1]
        await advance_openrouter_highlights(
            plan, api_key=config.openrouter_api_key, model=model,
            batch_id=batch_id, window_key=window_key, clip_length=clip_length,
            saved_windows=saved_windows, persist=persist, prompts=prompts,
        )
        return
    if provider == "ollama":
        from .services.ollama_highlight_batch import advance_ollama_highlights

        model = job["model"] if job else split_model_name(config.llm)[1]
        await advance_ollama_highlights(
            plan, base_url=config.resolve_ollama_base_url(), model=model,
            batch_id=batch_id, window_key=window_key, clip_length=clip_length,
            saved_windows=saved_windows, persist=persist, prompts=prompts,
        )
        return

    raise BatchConfigurationError(f"No batch adapter is available for provider '{provider}'.")


async def cancel_highlight_batch(job: dict, config) -> None:
    """Cancel the remote job when the adapter supports it."""
    provider = normalize_provider(job.get("provider") or "google")
    if provider == "google":
        from .services.gemini_highlight_batch import cancel_gemini_highlights

        await cancel_gemini_highlights(job, config.google_api_key)
        return
    if provider == "openai":
        from .services.openai_highlight_batch import cancel_openai_highlights

        await cancel_openai_highlights(job, config.openai_api_key)
        return
    if provider == "anthropic":
        from .services.anthropic_highlight_batch import cancel_anthropic_highlights

        await cancel_anthropic_highlights(job, config.anthropic_api_key)
        return
    if provider == "openrouter":
        from .services.openrouter_highlight_batch import cancel_openrouter_highlights

        await cancel_openrouter_highlights(job, config.openrouter_api_key)
        return
    if provider == "ollama":
        from .services.ollama_highlight_batch import cancel_ollama_highlights

        await cancel_ollama_highlights(job)
        return
    logger.info("No cancellation adapter for batch provider %s", provider)
