import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.services import social_caption_service as captions


async def test_caption_uses_haiku_and_grounded_clip_data(monkeypatch):
    run = AsyncMock(return_value=SimpleNamespace(output="  Watch this idea.  "))
    settings = {}

    def agent(model, **kwargs):
        settings.update(kwargs)
        settings["model"] = model.model_name
        return SimpleNamespace(run=run)

    monkeypatch.setattr(captions, "Agent", agent)
    result = await captions.generate_social_caption(
        "test-key", {"hook_title": "An idea", "text": "A real transcript"}, "instagram"
    )
    assert result == "Watch this idea."
    assert settings["model"] == "claude-haiku-5-5"
    assert "temperature" not in settings["model_settings"]
    assert json.loads(run.await_args.args[0]) == {
        "platform": "instagram", "headline": "An idea", "transcript": "A real transcript"
    }


@pytest.mark.parametrize("output", [" ", "x" * 2201])
async def test_rejects_invalid_caption(monkeypatch, output):
    monkeypatch.setattr(captions, "Agent", lambda *args, **kwargs: SimpleNamespace(
        run=AsyncMock(return_value=SimpleNamespace(output=output))
    ))
    with pytest.raises(ValueError):
        await captions.generate_social_caption("test-key", {"text": "Transcript"}, "youtube")


async def test_social_content_post_copy_uses_bounded_budgets_and_deadlines(monkeypatch):
    from src.services.social_content import generation
    from src.workflows import llm

    calls = []

    def fake_build_agent(output_type, system_prompt, *, structural, max_output_tokens=None):
        calls.append(("build", output_type.__name__, structural, max_output_tokens))
        return SimpleNamespace(name=output_type.__name__)

    async def fake_run(agent, prompt, *, timeout=None, stats=None, stage=""):
        calls.append(("run", agent.name, timeout, stage))
        if agent.name == "GeneratedPostCopy":
            return SimpleNamespace(output=generation.GeneratedPostCopy(title="", caption="Hello", hashtags=[]))
        return SimpleNamespace(output=generation.BatchGeneratedPostCopy(clips=[]))

    monkeypatch.setattr(llm, "build_agent", fake_build_agent)
    monkeypatch.setattr(llm, "run", fake_run)

    await generation.generate_post_copy({"id": "c1", "text": "hi"}, {}, "tiktok", [])
    await generation.generate_batch_post_copy([{"id": "c1", "text": "hi"}], {}, "tiktok", [])

    assert calls == [
        ("build", "GeneratedPostCopy", False, generation.POST_COPY_MAX_OUTPUT_TOKENS),
        ("run", "GeneratedPostCopy", 60, "social_captions"),
        ("build", "BatchGeneratedPostCopy", False, generation.BATCH_POST_COPY_MAX_OUTPUT_TOKENS),
        ("run", "BatchGeneratedPostCopy", 120, "social_captions"),
    ]
