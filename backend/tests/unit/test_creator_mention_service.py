"""Creator mentions: only handles the transcript backs up survive."""

from unittest.mock import AsyncMock

import pytest

from src.services import creator_mention_service as service
from src.services.creator_mention_service import (
    CreatorExtraction,
    CreatorMentionService,
    handle_in_transcript,
    prepare_transcript,
    request_creator_mentions,
    validate_extraction,
)

TRANSCRIPT = (
    "[00:00 - 00:04] Speaker A: Hey everyone, I'm Roshan.\n"
    "[00:05 - 00:09] Speaker A: Follow me on Instagram at roshan_89 and on YouTube at @roshan-yt.\n"
    "[00:10 - 00:14] Speaker B: And I'm Mira, find me on TikTok, mira underscore makes.\n"
    "[00:15 - 00:20] Speaker A: Elon Musk said something about this once."
)


def creator(name, role="guest", evidence="", **handles):
    return {
        "name": name,
        "role": role,
        "handles": {"youtube": "", "instagram": "", "tiktok": "", **handles},
        "evidence": evidence,
    }


def run(creators):
    return validate_extraction({"creators": creators}, prepare_transcript(TRANSCRIPT))


def test_prepare_transcript_drops_timestamps():
    prepared = prepare_transcript(TRANSCRIPT)
    assert "[00:" not in prepared
    assert prepared.startswith("Speaker A: Hey everyone")


def test_prepare_transcript_keeps_start_and_end_of_long_transcripts(monkeypatch):
    monkeypatch.setattr(service, "MAX_TRANSCRIPT_CHARS", 20)
    prepared = prepare_transcript("a" * 15 + "b" * 15)
    assert prepared == "a" * 10 + "\n[...]\n" + "b" * 10


def test_handles_with_evidence_in_the_transcript_are_kept():
    result = run([
        creator(
            "Roshan",
            role="host",
            evidence="Follow me on Instagram at roshan_89 and on YouTube at @roshan-yt.",
            instagram="@roshan_89",
            youtube="roshan-yt",
        )
    ])
    assert result["creators"] == [{
        "name": "Roshan",
        "role": "host",
        "handles": {"youtube": "roshan-yt", "instagram": "roshan_89"},
        "evidence": "Follow me on Instagram at roshan_89 and on YouTube at @roshan-yt.",
    }]
    assert result["rejected"] == []


def test_spelled_out_handles_count_as_literal():
    result = run([creator("Mira", evidence="find me on TikTok, mira underscore makes", tiktok="mira_makes")])
    assert result["creators"][0]["handles"] == {"tiktok": "mira_makes"}


def test_guessed_handles_are_dropped():
    result = run([
        creator(
            "Roshan",
            evidence="Follow me on Instagram at roshan_89",
            instagram="roshan_89",
            tiktok="roshan89",
        )
    ])
    assert result["creators"][0]["handles"] == {"instagram": "roshan_89"}
    assert result["rejected"] == [{"name": "Roshan", "provider": "tiktok", "reason": "not_in_transcript"}]


def test_handles_without_evidence_are_dropped_but_the_creator_stays():
    result = run([creator("Roshan", evidence="", instagram="roshan_89")])
    assert result["creators"] == [{"name": "Roshan", "role": "guest", "handles": {}, "evidence": ""}]
    assert result["rejected"][0]["reason"] == "no_evidence"


def test_invented_evidence_drops_every_handle():
    result = run([creator("Roshan", evidence="My handle is roshan_89 everywhere", instagram="roshan_89")])
    assert result["creators"][0]["handles"] == {}


def test_invalid_handles_are_rejected():
    result = run([creator("Roshan", evidence="Follow me on Instagram at roshan_89", instagram="roshan-89!")])
    assert result["rejected"][0]["reason"] == "invalid_handle"


def test_creators_not_in_the_transcript_are_dropped():
    result = run([creator("Somebody Else", evidence="")])
    assert result["creators"] == []


def test_duplicate_creators_and_unknown_roles_are_normalized():
    result = run([creator("Mira", role="Co-Host"), creator("mira")])
    assert result["creators"] == [{"name": "Mira", "role": "featured", "handles": {}, "evidence": ""}]


def test_handle_matching_needs_a_whole_token():
    folded = "follow roshan_890 and @mira.makes."
    assert not handle_in_transcript("roshan_89", folded)
    assert handle_in_transcript("mira.makes", folded)


def test_pydantic_output_is_accepted():
    extraction = CreatorExtraction.model_validate(
        {"creators": [creator("Roshan", evidence="I'm Roshan.")]}
    )
    assert validate_extraction(extraction, TRANSCRIPT)["creators"][0]["name"] == "Roshan"


@pytest.fixture
def repo(monkeypatch):
    task = {"id": "t1", "campaign_id": "c1", "creator_mentions_status": None, "creator_mentions": {}}
    mocks = {
        "task": task,
        "save": AsyncMock(),
        "status": AsyncMock(),
    }
    monkeypatch.setattr(service.TaskRepository, "get_task_by_id", AsyncMock(side_effect=lambda db, tid: task))
    monkeypatch.setattr(service.TaskRepository, "save_creator_mentions", mocks["save"])
    monkeypatch.setattr(service.TaskRepository, "set_creator_mentions_status", mocks["status"])
    monkeypatch.setattr(service, "load_task_transcript", AsyncMock(return_value=(TRANSCRIPT, "checkpoint")))
    return mocks


def db():
    session = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_extraction_stores_the_validated_profile(repo):
    extractor = AsyncMock(return_value=CreatorExtraction.model_validate({
        "creators": [creator("Roshan", evidence="Instagram at roshan_89", instagram="roshan_89", tiktok="guess")]
    }))
    result = await CreatorMentionService(db(), extractor=extractor).extract_for_task("t1")
    assert result["status"] == "completed"
    _db, task_id, profile, status = repo["save"].await_args.args
    assert (task_id, status) == ("t1", "completed")
    assert profile["transcript_source"] == "checkpoint"
    assert profile["creators"][0]["handles"] == {"instagram": "roshan_89"}
    # The model sees the transcript without timestamps.
    assert "[00:" not in extractor.await_args.args[0]


@pytest.mark.asyncio
async def test_completed_profiles_are_not_extracted_again(repo):
    repo["task"]["creator_mentions_status"] = "completed"
    extractor = AsyncMock()
    result = await CreatorMentionService(db(), extractor=extractor).extract_for_task("t1")
    assert result["status"] == "completed"
    extractor.assert_not_awaited()


@pytest.mark.asyncio
async def test_model_failure_is_recorded_not_raised(repo):
    extractor = AsyncMock(side_effect=RuntimeError("provider down"))
    result = await CreatorMentionService(db(), extractor=extractor).extract_for_task("t1")
    assert result == {"status": "failed"}
    repo["status"].assert_awaited_once()
    assert repo["status"].await_args.args[2] == "failed"
    repo["save"].assert_not_awaited()


@pytest.mark.asyncio
async def test_no_transcript_skips_the_model(repo, monkeypatch):
    monkeypatch.setattr(service, "load_task_transcript", AsyncMock(return_value=(None, "none")))
    extractor = AsyncMock()
    result = await CreatorMentionService(db(), extractor=extractor).extract_for_task("t1")
    assert result["status"] == "skipped"
    extractor.assert_not_awaited()


@pytest.mark.asyncio
async def test_request_queues_one_job_per_task(repo):
    queue = AsyncMock()
    assert await request_creator_mentions(db(), "t1", queue=queue) is True
    queue.enqueue_job.assert_awaited_once_with(
        "extract_task_creator_mentions",
        "t1",
        _queue_name="supoclip_ai",
        _job_id="creator_mentions:t1",
    )
    assert repo["status"].await_args.args[2] == "pending"


@pytest.mark.asyncio
async def test_request_skips_tasks_already_done(repo):
    queue = AsyncMock()
    repo["task"]["creator_mentions_status"] = "completed"
    assert await request_creator_mentions(db(), "t1", queue=queue) is False
    queue.enqueue_job.assert_not_awaited()


@pytest.mark.asyncio
async def test_request_extracts_tasks_without_a_campaign(repo):
    queue = AsyncMock()
    repo["task"]["campaign_id"] = None
    assert await request_creator_mentions(db(), "t1", queue=queue) is True
    queue.enqueue_job.assert_awaited_once_with(
        "extract_task_creator_mentions",
        "t1",
        _queue_name="supoclip_ai",
        _job_id="creator_mentions:t1",
    )


@pytest.mark.asyncio
async def test_request_tolerates_an_already_queued_job(repo):
    from src.workers.job_queue import DuplicateJobError

    queue = AsyncMock()
    queue.enqueue_job.side_effect = DuplicateJobError("exists")
    assert await request_creator_mentions(db(), "t1", queue=queue) is True
