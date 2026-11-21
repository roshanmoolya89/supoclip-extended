"""Unit tests for social content generation service, rules, and prompt assembly."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.social_content.generation import (
    GeneratedPostCopy,
    SocialContentGenerationService,
    assemble_and_fit_content,
    build_generation_prompt,
    merge_campaign_rules,
    request_social_content_generation,
)
from src.services.social_content.platforms import MentionResolution


def test_assemble_and_fit_content_for_expanded_platforms():
    from src.services.social_content.platforms import get_platform
    x_spec = get_platform("x")
    assert x_spec.caption_max == 280
    assert x_spec.title_max is None

    linkedin_spec = get_platform("linkedin")
    assert linkedin_spec.caption_max == 3000

    threads_spec = get_platform("threads")
    assert threads_spec.caption_max == 500

    # Content fitting for X truncates if caption exceeds 280
    copy = GeneratedPostCopy(title="Ignored on X", caption="X" * 300, hashtags=["tech"])
    resolution = MentionResolution(mentions={}, texts=[], unresolved=[])
    fitted = assemble_and_fit_content(copy, "x", {}, resolution)
    assert len(fitted["caption"]) <= 280
    assert fitted["title"] is None


# ---------------------------------------------------------------------------
# Rule Merging
# ---------------------------------------------------------------------------
def test_merge_campaign_rules_fallback_to_base():
    rules = {
        "tone": "enthusiastic",
        "caption_structure": "Hook then summary",
        "title_rules": "Under 60 chars",
        "hashtag_rules": {"required": ["podcast"], "optional": ["tech"], "max_count": 5},
    }
    merged = merge_campaign_rules(rules, {}, "youtube")
    assert merged["tone"] == "enthusiastic"
    assert merged["caption_structure"] == "Hook then summary"
    assert merged["title_rules"] == "Under 60 chars"
    assert merged["hashtag_rules"]["required"] == ["podcast"]


def test_merge_campaign_rules_with_platform_overrides():
    rules = {
        "tone": "casual",
        "caption_structure": "Base structure",
        "title_rules": "Base title",
        "hashtag_rules": {"required": ["base1"], "optional": ["base2"]},
    }
    overrides = {
        "youtube": {
            "title_rules": "YouTube specific title",
            "hashtags": ["ytextra", "base1"],  # base1 already in required
        },
        "instagram": {
            "caption_structure": "IG specific structure",
        },
    }
    yt_merged = merge_campaign_rules(rules, overrides, "youtube")
    assert yt_merged["title_rules"] == "YouTube specific title"
    assert yt_merged["caption_structure"] == "Base structure"
    # ytextra added to required without duplicating base1
    assert yt_merged["hashtag_rules"]["required"] == ["base1", "ytextra"]

    ig_merged = merge_campaign_rules(rules, overrides, "instagram")
    assert ig_merged["caption_structure"] == "IG specific structure"
    assert ig_merged["title_rules"] == "Base title"
    assert ig_merged["hashtag_rules"]["required"] == ["base1"]


# ---------------------------------------------------------------------------
# Prompt Assembly
# ---------------------------------------------------------------------------
def test_build_generation_prompt_includes_all_context():
    clip = {
        "hook_title": "Why AI is changing coding",
        "text": "In this clip we talk about transformers and future tech.",
        "workflow_meta": {
            "post_caption": "Part 1 of our AI series",
            "title": "Episode 1",
        },
    }
    rules = {
        "tone": "bold and punchy",
        "caption_structure": "Problem -> Solution -> CTA",
        "title_rules": "Must be a question",
        "mention_policy": "Tag host and guest",
        "credits_line": "Created with SupoClip",
        "hashtag_rules": {
            "required": ["ai", "tech"],
            "optional": ["future"],
            "max_count": 5,
        },
    }
    mention_tokens = ["@roshan_89", "{{mention.youtube}}"]

    prompt = build_generation_prompt(clip, rules, "youtube", mention_tokens)

    assert "Platform: Youtube" in prompt
    assert "Title length limit: 100" in prompt
    assert "Tone: bold and punchy" in prompt
    assert "Caption structure: Problem -> Solution -> CTA" in prompt
    assert "Title rules: Must be a question" in prompt
    assert "Mention policy: Tag host and guest" in prompt
    assert "Credits line: Created with SupoClip" in prompt
    assert "Required hashtags: ai, tech" in prompt
    assert "@roshan_89" in prompt
    assert "{{mention.youtube}}" in prompt
    assert "Headline / Hook: Why AI is changing coding" in prompt
    assert "Context / Draft Caption: Part 1 of our AI series" in prompt
    assert "Episode Title: Episode 1" in prompt
    assert "In this clip we talk about transformers" in prompt


def test_build_generation_prompt_for_platform_without_title():
    clip = {"text": "Simple transcript"}
    rules = {}
    prompt = build_generation_prompt(clip, rules, "instagram", [])
    assert "Platform: Instagram" in prompt
    assert "No separate title for this platform" in prompt


# ---------------------------------------------------------------------------
# Content Fitting & Assembly
# ---------------------------------------------------------------------------
def test_assemble_and_fit_content_required_tags_first():
    copy = GeneratedPostCopy(
        title="Valid YouTube Title",
        caption="Check out this clip with {{mention.youtube}}!",
        hashtags=["model_tag", "ai", "cool"],
    )
    merged_rules = {
        "hashtag_rules": {
            "required": ["must_have", "ai"],
            "optional": ["nice_to_have"],
            "max_count": 4,
        }
    }
    resolution = MentionResolution(
        mentions={"Roshan": None},
        texts=["{{mention.youtube}}"],
        unresolved=["{{mention.youtube}}"],
    )

    fitted = assemble_and_fit_content(copy, "youtube", merged_rules, resolution)

    assert fitted["title"] == "Valid YouTube Title"
    assert fitted["caption"] == "Check out this clip with {{mention.youtube}}!"
    # Required tags first, deduplicated: must_have, ai, then model_tag, cool
    assert fitted["hashtags"][:2] == ["must_have", "ai"]
    assert len(fitted["hashtags"]) <= 4
    # Detects the placeholder in the caption
    assert fitted["unresolved"] == ["{{mention.youtube}}"]
    assert fitted["mentions"] == {"Roshan": None}


def test_assemble_and_fit_content_instagram_has_no_title():
    copy = GeneratedPostCopy(
        title="Ignored title",
        caption="Instagram post caption",
        hashtags=["ig", "reels"],
    )
    merged_rules = {}
    resolution = MentionResolution(
        mentions={"Alice": "@alice_ig"},
        texts=["@alice_ig"],
        unresolved=[],
    )

    fitted = assemble_and_fit_content(copy, "instagram", merged_rules, resolution)
    assert fitted["title"] is None
    assert fitted["caption"] == "Instagram post caption"
    assert fitted["unresolved"] == []
    assert fitted["mentions"] == {"Alice": "@alice_ig"}


# ---------------------------------------------------------------------------
# Generation Service
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_generate_clip_content_calls_repo():
    db = AsyncMock()
    mock_copy = GeneratedPostCopy(
        title="Test Title",
        caption="Test Caption",
        hashtags=["test1", "test2"],
    )
    mock_generator = AsyncMock(return_value=mock_copy)
    service = SocialContentGenerationService(db, generator=mock_generator)

    task = {
        "id": "t1",
        "user_id": "u1",
        "creator_mentions": {"creators": [{"name": "Host", "handles": {"youtube": "host_yt"}}]},
    }
    clip = {
        "id": "c1",
        "hook_title": "Hook",
        "text": "Transcript",
    }
    campaign = {
        "id": "camp1",
        "rules": {"tone": "punchy"},
        "platform_overrides": {},
    }

    with patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock) as mock_upsert:
        mock_upsert.return_value = {"id": "row1", "title": "Test Title"}
        result = await service.generate_clip_content(task, clip, campaign, "youtube")

        assert result == {"id": "row1", "title": "Test Title"}
        mock_generator.assert_called_once()
        mock_upsert.assert_called_once()
        call_kwargs = mock_upsert.call_args[1]
        assert call_kwargs["user_id"] == "u1"
        assert call_kwargs["task_id"] == "t1"
        assert call_kwargs["clip_id"] == "c1"
        assert call_kwargs["campaign_id"] == "camp1"
        assert call_kwargs["provider"] == "youtube"
        assert call_kwargs["title"] == "Test Title"
        assert call_kwargs["caption"] == "Test Caption"
        assert call_kwargs["mentions"] == {"Host": "@host_yt"}


@pytest.mark.asyncio
async def test_generate_for_task_runs_for_all_clips():
    db = AsyncMock()
    mock_copy = GeneratedPostCopy(title="T", caption="C", hashtags=[])
    service = SocialContentGenerationService(db, generator=AsyncMock(return_value=mock_copy))

    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
        "creator_mentions": {},
    }
    campaign = {
        "id": "camp1",
        "platforms": ["youtube", "instagram"],
        "rules": {},
    }
    clips = [{"id": "c1"}, {"id": "c2"}]

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clips_by_task", new_callable=AsyncMock, return_value=clips),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock) as mock_upsert,
    ):
        mock_upsert.return_value = {"id": "ok"}
        result = await service.generate_for_task("t1")

        assert result["status"] == "completed"
        # 2 clips × 2 platforms = 4 generations
        assert result["generated_count"] == 4
        assert result["clips_count"] == 2
        assert mock_upsert.call_count == 4


@pytest.mark.asyncio
async def test_generate_for_task_stale_only_filters():
    db = AsyncMock()
    service = SocialContentGenerationService(db, generator=AsyncMock(return_value=GeneratedPostCopy(title="", caption="", hashtags=[])))

    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
    }
    campaign = {"id": "camp1", "platforms": ["youtube"], "rules": {}}
    clips = [{"id": "c1"}, {"id": "c2"}]
    # c1 is fresh (stale=False), c2 is stale (stale=True)
    existing_rows = [
        {"clip_id": "c1", "provider": "youtube", "stale": False},
        {"clip_id": "c2", "provider": "youtube", "stale": True},
    ]

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clips_by_task", new_callable=AsyncMock, return_value=clips),
        patch("src.repositories.campaign_repository.CampaignRepository.list_clip_content", new_callable=AsyncMock, return_value=existing_rows),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock) as mock_upsert,
    ):
        mock_upsert.return_value = {"id": "ok"}
        result = await service.generate_for_task("t1", stale_only=True)

        assert result["status"] == "completed"
        # Only c2 should be regenerated
        assert result["generated_count"] == 1
        assert mock_upsert.call_count == 1
        assert mock_upsert.call_args[1]["clip_id"] == "c2"


@pytest.mark.asyncio
async def test_generate_for_clip_extracts_mentions_if_not_done():
    db = AsyncMock()
    mock_copy = GeneratedPostCopy(title="T", caption="C", hashtags=[])
    service = SocialContentGenerationService(db, generator=AsyncMock(return_value=mock_copy))

    # Task has campaign but creator_mentions_status is None
    task_before = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": None,
    }
    task_after = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
        "creator_mentions": {"creators": []},
    }
    campaign = {"id": "camp1", "rules": {}}
    clip = {"id": "c1", "task_id": "t1", "text": "Clip transcript"}

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, side_effect=[task_before, task_after]),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clip_by_id", new_callable=AsyncMock, return_value=clip),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock, return_value={"id": "row1"}),
        patch("src.services.creator_mention_service.CreatorMentionService.extract_for_task", new_callable=AsyncMock) as mock_extract,
    ):
        result = await service.generate_for_clip("u1", task_id="t1", clip_id="c1", provider="youtube")
        assert result == {"id": "row1"}
        mock_extract.assert_awaited_once_with("t1")


@pytest.mark.asyncio
async def test_request_social_content_generation():
    db = AsyncMock()
    task = {"id": "t1", "campaign_id": "camp1"}
    mock_queue = AsyncMock()

    with patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task):
        queued = await request_social_content_generation(db, "t1", queue=mock_queue)
        assert queued is True
        mock_queue.enqueue_job.assert_called_once()
        call_args = mock_queue.enqueue_job.call_args
        assert call_args[0][0] == "generate_task_social_content"
        assert call_args[0][1] == "t1"
        assert call_args[1]["_queue_name"] == "supoclip_ai"
        assert call_args[1]["_job_id"] == "social_content:t1"


@pytest.mark.asyncio
async def test_request_social_content_generation_queues_without_explicit_campaign():
    db = AsyncMock()
    task = {"id": "t1", "campaign_id": None}
    mock_queue = AsyncMock()

    with patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task):
        queued = await request_social_content_generation(db, "t1", queue=mock_queue)
        assert queued is True
        mock_queue.enqueue_job.assert_called_once()


@pytest.mark.asyncio
async def test_request_social_content_generation_skips_missing_task():
    db = AsyncMock()
    mock_queue = AsyncMock()

    with patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=None):
        queued = await request_social_content_generation(db, "t1", queue=mock_queue)
        assert queued is False
        mock_queue.enqueue_job.assert_not_called()


# ---------------------------------------------------------------------------
# API Route Tests
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_get_social_content_route_happy_path(monkeypatch):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from src.api.routes import tasks
    from src.database import get_db

    task = {"id": "task-1", "user_id": "user-1", "campaign_id": "camp-1"}
    monkeypatch.setattr("src.api.routes.tasks._get_user_id_from_headers", AsyncMock(return_value="user-1"))
    
    mock_service = MagicMock()
    mock_service.task_repo.get_task_by_id = AsyncMock(return_value=task)
    monkeypatch.setattr(tasks, "TaskService", lambda db: mock_service)

    fake_rows = [
        {"id": "r1", "clip_id": "c1", "provider": "youtube", "title": "YT Title", "caption": "YT Caption"},
        {"id": "r2", "clip_id": "c1", "provider": "instagram", "title": None, "caption": "IG Caption"},
    ]
    monkeypatch.setattr(
        "src.repositories.campaign_repository.CampaignRepository.list_clip_content",
        AsyncMock(return_value=fake_rows),
    )

    app = FastAPI()
    app.include_router(tasks.router)
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        resp = await http.get("/tasks/task-1/social-content")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["content"]) == 2
        assert data["content"][0]["provider"] == "youtube"


@pytest.mark.asyncio
async def test_get_social_content_route_requires_owner(monkeypatch):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from src.api.routes import tasks
    from src.database import get_db

    task = {"id": "task-1", "user_id": "owner-user"}
    monkeypatch.setattr("src.api.routes.tasks._get_user_id_from_headers", AsyncMock(return_value="other-user"))
    
    mock_service = MagicMock()
    mock_service.task_repo.get_task_by_id = AsyncMock(return_value=task)
    monkeypatch.setattr(tasks, "TaskService", lambda db: mock_service)

    app = FastAPI()
    app.include_router(tasks.router)
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        resp = await http.get("/tasks/task-1/social-content")
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_regenerate_social_content_route_happy_path(monkeypatch):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from src.api.routes import tasks
    from src.database import get_db

    task = {"id": "task-1", "user_id": "user-1", "campaign_id": "camp-1"}
    monkeypatch.setattr("src.api.routes.tasks._get_user_id_from_headers", AsyncMock(return_value="user-1"))
    
    mock_service = MagicMock()
    mock_service.task_repo.get_task_by_id = AsyncMock(return_value=task)
    mock_service.clip_repo.get_clip_by_id = AsyncMock(return_value={"id": "c1", "task_id": "task-1"})
    monkeypatch.setattr(tasks, "TaskService", lambda db: mock_service)

    mock_request = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "src.services.social_content.generation.request_social_content_generation",
        mock_request,
    )

    app = FastAPI()
    app.include_router(tasks.router)
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        resp = await http.post(
            "/tasks/task-1/social-content/regenerate",
            json={"clip_id": "c1", "provider": "youtube", "stale_only": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "queued"
        assert data["task_id"] == "task-1"
        assert data["clip_id"] == "c1"
        assert data["provider"] == "youtube"
        assert data["stale_only"] is True


@pytest.mark.asyncio
async def test_regenerate_social_content_route_no_campaign(monkeypatch):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from src.api.routes import tasks
    from src.database import get_db

    task = {"id": "task-1", "user_id": "user-1", "campaign_id": None}
    monkeypatch.setattr("src.api.routes.tasks._get_user_id_from_headers", AsyncMock(return_value="user-1"))
    
    mock_service = MagicMock()
    mock_service.task_repo.get_task_by_id = AsyncMock(return_value=task)
    monkeypatch.setattr(tasks, "TaskService", lambda db: mock_service)

    app = FastAPI()
    app.include_router(tasks.router)
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        resp = await http.post("/tasks/task-1/social-content/regenerate")
        assert resp.status_code == 400
        assert "No campaign is attached" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_generate_for_task_uses_batch_generator_in_chunks_of_5():
    from src.services.social_content.generation import ClipPostCopyItem

    db = AsyncMock()
    # 7 clips -> 2 batches: batch 1 of 5, batch 2 of 2
    clips = [{"id": f"c{i}"} for i in range(1, 8)]

    async def mock_batch_gen(batch_clips, rules, provider, tokens, *, stats=None):
        return [
            ClipPostCopyItem(clip_id=c["id"], title=f"Title {c['id']}", caption=f"Caption {c['id']}", hashtags=[])
            for c in batch_clips
        ]

    mock_batch = AsyncMock(side_effect=mock_batch_gen)
    service = SocialContentGenerationService(db, batch_generator=mock_batch)

    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
    }
    campaign = {"id": "camp1", "platforms": ["youtube"], "rules": {}}

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clips_by_task", new_callable=AsyncMock, return_value=clips),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock) as mock_upsert,
    ):
        mock_upsert.return_value = {"id": "ok"}
        result = await service.generate_for_task("t1")

        assert result["status"] == "completed"
        assert result["generated_count"] == 7
        assert mock_upsert.call_count == 7
        # 7 clips / 5 = 2 batches
        assert mock_batch.call_count == 2
        # First call has 5 clips, second has 2 clips
        assert len(mock_batch.call_args_list[0][0][0]) == 5
        assert len(mock_batch.call_args_list[1][0][0]) == 2


@pytest.mark.asyncio
async def test_generate_for_task_falls_back_to_individual_on_batch_failure():
    db = AsyncMock()
    clips = [{"id": "c1"}, {"id": "c2"}]

    # Batch generator fails
    mock_batch = AsyncMock(side_effect=RuntimeError("LLM batch rate limited"))
    # Individual generator succeeds
    mock_individual = AsyncMock(return_value=GeneratedPostCopy(title="T", caption="C", hashtags=[]))

    service = SocialContentGenerationService(
        db, generator=mock_individual, batch_generator=mock_batch
    )

    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
    }
    campaign = {"id": "camp1", "platforms": ["youtube"], "rules": {}}

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clips_by_task", new_callable=AsyncMock, return_value=clips),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock) as mock_upsert,
    ):
        mock_upsert.return_value = {"id": "ok"}
        result = await service.generate_for_task("t1")

        assert result["status"] == "completed"
        # Both clips succeeded via fallback individual generator!
        assert result["generated_count"] == 2
        assert mock_upsert.call_count == 2
        assert mock_batch.call_count == 1
        assert mock_individual.call_count == 2


@pytest.mark.asyncio
async def test_generate_for_task_tracks_and_saves_token_stats():
    db = AsyncMock()
    clips = [{"id": "c1"}, {"id": "c2"}]

    async def fake_batch(batch, rules, prov, mentions, stats=None):
        if stats is not None:
            stats.llm_calls += 1
            entry = stats.stages.setdefault("social_captions", {"calls": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0})
            entry["calls"] += 1
            entry["input_tokens"] += 450
            entry["output_tokens"] += 120
            entry["seconds"] += 0.8
        from src.services.social_content.generation import ClipPostCopyItem
        return [ClipPostCopyItem(clip_id=c["id"], title="T", caption="C", hashtags=[]) for c in batch]

    service = SocialContentGenerationService(db, batch_generator=fake_batch)

    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
        "workflow": "series",
        "workflow_plan": {"version": "wf-v1", "stats": {"llm_calls": 2, "stages": {"outline": {"calls": 1, "input_tokens": 500, "output_tokens": 100}}}},
    }
    campaign = {"id": "camp1", "platforms": ["youtube"], "rules": {}}

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clips_by_task", new_callable=AsyncMock, return_value=clips),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock, return_value={"id": "ok"}),
        patch("src.repositories.task_repository.TaskRepository.save_workflow_plan", new_callable=AsyncMock) as mock_save_plan,
    ):
        result = await service.generate_for_task("t1")

        assert result["status"] == "completed"
        assert result["tokens"] == {"input_tokens": 450, "output_tokens": 120, "total_tokens": 570}
        mock_save_plan.assert_awaited_once()
        saved_plan = mock_save_plan.await_args.args[2]
        assert saved_plan["stats"]["llm_calls"] == 3
        assert saved_plan["stats"]["stages"]["social_captions"]["input_tokens"] == 450
        assert saved_plan["stats"]["stages"]["social_captions"]["output_tokens"] == 120


@pytest.mark.asyncio
async def test_generate_for_clip_records_tokens():
    db = AsyncMock()
    clip = {"id": "c1", "task_id": "t1"}

    async def fake_gen(clip, rules, prov, mentions, stats=None):
        if stats is not None:
            stats.llm_calls += 1
            entry = stats.stages.setdefault("social_captions", {"calls": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0})
            entry["calls"] += 1
            entry["input_tokens"] += 200
            entry["output_tokens"] += 80
            entry["seconds"] += 0.4
        return GeneratedPostCopy(title="T", caption="C", hashtags=[])

    service = SocialContentGenerationService(db, generator=fake_gen)

    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": "camp1",
        "creator_mentions_status": "completed",
    }
    campaign = {"id": "camp1", "platforms": ["youtube"], "rules": {}}

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_campaign", new_callable=AsyncMock, return_value=campaign),
        patch("src.repositories.clip_repository.ClipRepository.get_clip_by_id", new_callable=AsyncMock, return_value=clip),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock, return_value={"id": "ok"}),
        patch("src.repositories.task_repository.TaskRepository.save_workflow_plan", new_callable=AsyncMock) as mock_save_plan,
    ):
        result = await service.generate_for_clip("u1", task_id="t1", clip_id="c1", provider="youtube")

        assert result["tokens"] == {"input_tokens": 200, "output_tokens": 80, "total_tokens": 280}
        mock_save_plan.assert_awaited_once()
        saved_plan = mock_save_plan.await_args.args[2]
        assert saved_plan["stats"]["llm_calls"] == 1
        assert saved_plan["stats"]["stages"]["social_captions"]["input_tokens"] == 200
        assert saved_plan["stats"]["stages"]["social_captions"]["output_tokens"] == 80


@pytest.mark.asyncio
async def test_generate_for_clip_with_null_campaign_uses_standard_social_without_mutating_task():
    db = AsyncMock()
    clip = {"id": "c1", "task_id": "t1", "title": "Clip", "text": "Transcript", "start": 0, "end": 10}

    captured_campaign = {}

    async def fake_gen(clip_input, rules, provider, tokens, *, stats=None):
        captured_campaign["rules"] = rules
        return GeneratedPostCopy(title="Standard Title", caption="Standard Caption", hashtags=[])

    service = SocialContentGenerationService(db, generator=fake_gen)
    task = {
        "id": "t1",
        "user_id": "u1",
        "campaign_id": None,
        "creator_mentions_status": "completed",
    }
    default_camp = {"id": "camp-default", "name": "Default Campaign", "platforms": ["youtube"], "rules": {"tone": "promotional"}}

    with (
        patch("src.repositories.task_repository.TaskRepository.get_task_by_id", new_callable=AsyncMock, return_value=task),
        patch("src.repositories.campaign_repository.CampaignRepository.get_default_campaign", new_callable=AsyncMock, return_value=default_camp) as mock_get_default,
        patch("src.repositories.task_repository.TaskRepository.set_task_campaign", new_callable=AsyncMock) as mock_set_campaign,
        patch("src.repositories.clip_repository.ClipRepository.get_clip_by_id", new_callable=AsyncMock, return_value=clip),
        patch("src.repositories.campaign_repository.CampaignRepository.upsert_clip_content", new_callable=AsyncMock, return_value={"id": "ok"}),
        patch("src.repositories.task_repository.TaskRepository.save_workflow_plan", new_callable=AsyncMock),
    ):
        result = await service.generate_for_clip("u1", task_id="t1", clip_id="c1", provider="youtube")
        assert result["id"] == "ok"
        # Task was not mutated with the default campaign
        mock_set_campaign.assert_not_called()
        mock_get_default.assert_not_called()
        # Rules used are Standard Social tone
        assert captured_campaign["rules"]["tone"] == "engaging and crisp"


