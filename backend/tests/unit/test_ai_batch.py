from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.ai_batch import (
    BatchConfigurationError,
    advance_highlight_batch,
    cancel_highlight_batch,
    has_pending_batch,
    pending_batch_job,
    resolve_batch_provider,
)


def config(**overrides):
    values = {
        "llm": "google-gla:gemini-3-flash-preview",
        "ai_batch_provider": None,
        "youtube_gemini_batch_analysis": False,
        "google_api_key": "test-key",
        "openai_api_key": "test-openai-key",
        "anthropic_api_key": "test-anthropic-key",
        "openrouter_api_key": "test-openrouter-key",
        "resolve_ollama_base_url": lambda: "http://localhost:11434/v1",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_explicit_provider_selects_a_matching_adapter():
    assert resolve_batch_provider(config(ai_batch_provider="gemini")) == "google"
    assert resolve_batch_provider(config(ai_batch_provider="google-gla")) == "google"


def test_explicit_provider_without_an_adapter_is_rejected_before_submission():
    with pytest.raises(BatchConfigurationError, match="no batch adapter"):
        resolve_batch_provider(config(ai_batch_provider="unsupported"))


def test_explicit_openai_provider_matches_an_openai_model():
    assert resolve_batch_provider(config(llm="openai:gpt-5-mini", ai_batch_provider="openai")) == "openai"


def test_explicit_provider_must_match_the_configured_llm():
    with pytest.raises(BatchConfigurationError, match="must match the provider in LLM"):
        resolve_batch_provider(config(llm="openai:gpt-6", ai_batch_provider="google"))


def test_legacy_gemini_flag_keeps_enabling_the_gemini_adapter():
    assert resolve_batch_provider(config(youtube_gemini_batch_analysis=True)) == "google"
    assert resolve_batch_provider(config(youtube_gemini_batch_analysis=True, llm="openai:gpt-6")) is None
    assert resolve_batch_provider(config(youtube_gemini_batch_analysis=False)) is None


def test_pending_job_reads_the_neutral_key_and_normalizes_legacy_state():
    neutral = pending_batch_job({"ai_batch": {"provider": "google", "state": "submitting", "keys": ["0"]}})
    assert neutral["provider"] == "google"
    assert neutral["state"] == "submitting"

    legacy_plan = {"gemini_batch": {"name": "batches/demo", "keys": ["0"]}}
    legacy = pending_batch_job(legacy_plan)
    assert legacy["provider"] == "google"
    assert legacy["state"] == "submitted"
    assert has_pending_batch(legacy_plan) is True

    assert pending_batch_job({"ai_batch": None, "gemini_batch": None}) is None
    assert has_pending_batch({}) is False


@pytest.mark.asyncio
async def test_advance_uses_the_saved_job_provider_and_model(monkeypatch):
    saved = AsyncMock()
    monkeypatch.setattr("src.services.gemini_highlight_batch.advance_gemini_highlights", saved)
    plan = {"ai_batch": {"provider": "google", "model": "gemini-3-flash-preview", "window_key": "k", "keys": ["0"]}}
    persist = AsyncMock()

    await advance_highlight_batch(
        plan, config=config(), batch_id="demo", window_key="k", clip_length="auto",
        saved_windows={}, persist=persist, prompts=None,
    )

    assert saved.await_args.kwargs["model"] == "gemini-3-flash-preview"
    assert saved.await_args.kwargs["api_key"] == "test-key"
    assert saved.await_args.args[0] is plan


@pytest.mark.asyncio
async def test_advance_derives_the_model_from_the_configured_llm(monkeypatch):
    saved = AsyncMock()
    monkeypatch.setattr("src.services.gemini_highlight_batch.advance_gemini_highlights", saved)

    await advance_highlight_batch(
        {}, config=config(youtube_gemini_batch_analysis=True), batch_id="demo", window_key="k",
        clip_length="auto", saved_windows={}, persist=AsyncMock(), prompts={"0": "Window"},
    )

    assert saved.await_args.kwargs["model"] == "gemini-3-flash-preview"


@pytest.mark.asyncio
async def test_advance_refuses_when_no_provider_is_enabled():
    with pytest.raises(BatchConfigurationError, match="not enabled"):
        await advance_highlight_batch(
            {}, config=config(), batch_id="demo", window_key="k", clip_length="auto",
            saved_windows={}, persist=AsyncMock(),
        )


@pytest.mark.asyncio
async def test_cancel_dispatches_to_the_google_adapter(monkeypatch):
    cancelled = AsyncMock()
    monkeypatch.setattr("src.services.gemini_highlight_batch.cancel_gemini_highlights", cancelled)

    await cancel_highlight_batch({"provider": "google", "name": "batches/demo"}, config())

    cancelled.assert_awaited_once_with({"provider": "google", "name": "batches/demo"}, "test-key")


@pytest.mark.asyncio
async def test_cancel_without_an_adapter_is_a_noop(monkeypatch):
    cancelled = AsyncMock()
    monkeypatch.setattr("src.services.gemini_highlight_batch.cancel_gemini_highlights", cancelled)

    await cancel_highlight_batch({"provider": "openai", "name": "batch_demo"}, config())

    cancelled.assert_not_awaited()


@pytest.mark.asyncio
async def test_advance_dispatches_the_saved_openai_provider(monkeypatch):
    saved = AsyncMock()
    monkeypatch.setattr("src.services.openai_highlight_batch.advance_openai_highlights", saved)
    plan = {"ai_batch": {"provider": "openai", "model": "gpt-5-mini", "window_key": "k", "keys": ["0"]}}

    await advance_highlight_batch(
        plan,
        config=config(llm="openai:gpt-5-mini", ai_batch_provider="openai"),
        batch_id="demo",
        window_key="k",
        clip_length="auto",
        saved_windows={},
        persist=AsyncMock(),
        prompts={"0": "Window"},
    )

    assert saved.await_args.kwargs["model"] == "gpt-5-mini"
    assert saved.await_args.kwargs["api_key"] == "test-openai-key"
    assert saved.await_args.args[0] is plan


@pytest.mark.asyncio
async def test_cancel_dispatches_to_the_openai_adapter(monkeypatch):
    cancelled = AsyncMock()
    monkeypatch.setattr("src.services.openai_highlight_batch.cancel_openai_highlights", cancelled)

    await cancel_highlight_batch(
        {"provider": "openai", "name": "batch_demo"},
        config(llm="openai:gpt-5-mini", ai_batch_provider="openai"),
    )

    cancelled.assert_awaited_once_with(
        {"provider": "openai", "name": "batch_demo"},
        "test-openai-key",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("provider,llm,adapter,credential", [
    ("anthropic", "anthropic:claude-sonnet-5-5", "anthropic", "test-anthropic-key"),
    ("openrouter", "openrouter:anthropic/claude-sonnet-5.5", "openrouter", "test-openrouter-key"),
    ("ollama", "ollama:synthetic-model", "ollama", None),
])
async def test_advance_dispatches_remaining_providers(monkeypatch, provider, llm, adapter, credential):
    saved = AsyncMock()
    monkeypatch.setattr(
        f"src.services.{adapter}_highlight_batch.advance_{adapter}_highlights", saved,
    )
    runtime = config(llm=llm, ai_batch_provider=provider)
    await advance_highlight_batch(
        {}, config=runtime, batch_id="demo", window_key="same",
        clip_length="auto", saved_windows={}, persist=AsyncMock(), prompts={"one": "Transcript"},
    )
    assert saved.await_args.kwargs["model"] == llm.split(":", 1)[1]
    if credential:
        assert saved.await_args.kwargs["api_key"] == credential
    else:
        assert saved.await_args.kwargs["base_url"] == "http://localhost:11434/v1"
