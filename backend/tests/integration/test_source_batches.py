import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.api.routes import tasks
from src.repositories.task_batch_repository import dispatch_batch_parts
from src.repositories.task_repository import TaskRepository
from tests.fixtures.factories import create_clip, create_user
from tests.integration.test_upload_idempotency import _headers_for


@pytest.mark.asyncio
async def test_long_youtube_can_select_a_range_with_direct_downloads(client, app, db_session, monkeypatch):
    user_id = str(uuid4())
    await create_user(db_session, user_id=user_id)
    headers = _headers_for(user_id)
    url = "https://youtu.be/AbCdEfG1234"
    config = app.state.config
    monkeypatch.setattr(config, "youtube_proxy_url", "")
    monkeypatch.setattr(config, "media_storage", "local")
    monkeypatch.setattr(config, "max_source_part_duration_seconds", 5400)
    monkeypatch.setattr(config, "max_source_video_duration_seconds", 43200)

    async def preflight(*_args):
        return {"duration": 27363, "title": "Long YouTube recording"}

    monkeypatch.setattr(tasks, "_preflight_youtube_source", preflight)

    checked = await client.post("/tasks/source-preflight", json={"url": url}, headers=headers)
    assert checked.status_code == 200, checked.text
    assert checked.json()["requires_range"] is True
    assert checked.json()["range_download_capability"] == "efficient"
    assert checked.json()["full_download_available"] is False

    body = {"source": {"url": url}}
    requires_range = await client.post("/tasks/", headers=headers, json=body)
    assert requires_range.status_code == 422, requires_range.text
    assert requires_range.json()["detail"]["code"] == "SOURCE_RANGE_REQUIRED"

    body["source_processing"] = {"mode": "single_range", "range_start_seconds": 14400, "range_end_seconds": 14430}
    confirmed = await client.post("/tasks/", headers={**headers, "Idempotency-Key": "youtube-direct-range"}, json=body)
    assert confirmed.status_code == 200, confirmed.text
    parts = confirmed.json()["parts"]
    assert [(part["start_seconds"], part["end_seconds"]) for part in parts] == [(14400, 14430)]


@pytest.mark.asyncio
async def test_self_hosted_long_vod_uses_server_ceiling_and_can_select_a_range(client, app, db_session, monkeypatch):
    user_id = str(uuid4())
    await create_user(db_session, user_id=user_id)
    headers = _headers_for(user_id)
    url = "https://www.twitch.tv/videos/100654325"
    config = app.state.config
    config.max_source_part_duration_seconds = 10800
    config.max_source_video_duration_seconds = 43200
    monkeypatch.setattr(tasks, "fetch_stream_info", lambda *_args, **_kwargs: {"duration": 87067, "title": "Long demo VOD"})
    preflight_path = "/tasks/source-preflight"
    queue = app.state.queue_adapter
    before = len(queue.enqueued_jobs)

    rejected = await client.post(preflight_path, json={"url": url}, headers=headers)
    assert rejected.status_code == 422
    detail = rejected.json()["detail"]
    assert detail["code"] == "SOURCE_DURATION_LIMIT"
    assert detail["max_duration_seconds"] == 43200
    assert "This server accepts original recordings up to 720 minutes" in detail["message"]
    assert len(queue.enqueued_jobs) == before

    config.max_source_video_duration_seconds = 90000
    preflight = await client.post(preflight_path, json={"url": url}, headers=headers)
    assert preflight.status_code == 200, preflight.text
    assert preflight.json()["part_limit_seconds"] == 10800
    assert preflight.json()["estimated_part_counts"] == {"3600": 25, "5400": 17}
    assert len(queue.enqueued_jobs) == before

    created = await client.post("/tasks/", headers={**headers, "Idempotency-Key": "late-vod-range"}, json={
        "source": {"url": url},
        "source_processing": {"mode": "single_range", "range_start_seconds": 86400, "range_end_seconds": 86490},
    })
    assert created.status_code == 200, created.text
    assert [(part["start_seconds"], part["end_seconds"]) for part in created.json()["parts"]] == [(86400, 86490)]
    assert len(queue.enqueued_jobs) == before + 1


@pytest.mark.asyncio
async def test_source_preflight_reuses_verified_metadata_until_expiry(client, app, db_session, monkeypatch):
    user_id, other_user = str(uuid4()), str(uuid4())
    await create_user(db_session, user_id=user_id)
    await create_user(db_session, user_id=other_user)
    headers = _headers_for(user_id)
    url = "https://www.twitch.tv/videos/100654323"
    other_url = "https://www.twitch.tv/videos/100654324"
    probes = []

    async def preflight(link, _source, limit):
        probes.append((link, limit))
        return {"duration": 28800, "title": "Eight-hour demo recording"}

    monkeypatch.setattr(tasks, "_SOURCE_PREFLIGHT_TTL_SECONDS", 2)
    monkeypatch.setattr(tasks, "_preflight_stream_source", preflight)
    app.state.config.max_source_part_duration_seconds = 5400
    preflight_path = "/tasks/source-preflight"
    before = len(app.state.queue_adapter.enqueued_jobs)
    assert (await client.post(preflight_path, json={"url": url})).status_code == 401
    response = await client.post(preflight_path, json={"url": url}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["source_duration_seconds"] == 28800
    assert response.json()["requires_range"] is True
    assert response.json()["estimated_part_counts"] == {"3600": 8, "5400": 6}
    assert (await client.post("/tasks/", json={"source": {"url": url}}, headers=headers)).json()["detail"]["code"] == "SOURCE_RANGE_REQUIRED"
    assert len(probes) == 1
    assert len(app.state.queue_adapter.enqueued_jobs) == before

    for link, auth in ((url, _headers_for(other_user)), (other_url, headers)):
        assert (await client.post(preflight_path, json={"url": link}, headers=auth)).status_code == 200
    assert len(probes) == 3
    app.state.config.max_source_video_duration_seconds += 60
    assert (await client.post(preflight_path, json={"url": url}, headers=headers)).status_code == 200
    assert len(probes) == 4
    assert probes[-1][1] == probes[0][1] + 60

    await asyncio.sleep(2.1)
    assert (await client.post(preflight_path, json={"url": url}, headers=headers)).status_code == 200
    assert len(probes) == 5


@pytest.mark.asyncio
async def test_long_vod_admission_dispatch_replay_retry_and_cancel(client, app, db_session, monkeypatch):
    user_id = str(uuid4())
    await create_user(db_session, user_id=user_id)
    headers = _headers_for(user_id)
    url = "https://www.twitch.tv/videos/100654321"
    body = {"source": {"url": url}}

    async def preflight(_url, _source, limit):
        assert limit >= 28800
        return {"duration": 28800, "title": "Eight-hour demo recording"}

    monkeypatch.setattr(tasks, "_preflight_stream_source", preflight)
    rejected = await client.post("/tasks/", json=body, headers=headers)
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["detail"]["code"] == "SOURCE_RANGE_REQUIRED"
    assert rejected.json()["detail"]["estimated_part_counts"] == {"3600": 8, "5400": 6}

    body["source_processing"] = {"mode": "split_full_source", "part_size_seconds": 5400}
    headers["Idempotency-Key"] = "long-vod-unique-submit"
    queue = app.state.queue_adapter
    original_enqueue = queue.enqueue_processing_job

    async def temporarily_down(*args, **kwargs):
        raise ConnectionError("test Redis failure")

    with monkeypatch.context() as failure:
        failure.setattr(queue, "enqueue_processing_job", temporarily_down)
        created = await client.post("/tasks/", json=body, headers=headers)
    assert created.status_code == 200, created.text
    batch = created.json()
    assert batch["status"] == "queued"
    assert [(part["start_seconds"], part["end_seconds"]) for part in batch["parts"]] == [
        (0, 5400), (5400, 10800), (10800, 16200), (16200, 21600), (21600, 27000), (27000, 28800),
    ]
    assert queue.enqueue_processing_job == original_enqueue
    before = len(queue.enqueued_jobs)
    assert await dispatch_batch_parts(db_session, queue, batch_id=batch["batch_id"]) == 6
    assert [job["args"][0] for job in queue.enqueued_jobs[before:]] == [part["task_id"] for part in batch["parts"]]

    replay = await client.post("/tasks/", json=body, headers=headers)
    assert replay.json()["batch_id"] == batch["batch_id"]
    assert len(queue.enqueued_jobs) == before + 6
    different_selection = {**body, "source_processing": {"mode": "single_range", "range_start_seconds": 7200, "range_end_seconds": 7260}}
    assert (await client.post("/tasks/", json=different_selection, headers=headers)).status_code == 409
    one_section = await client.post("/tasks/", json=different_selection, headers={**headers, "Idempotency-Key": "long-vod-one-section"})
    assert one_section.status_code == 200, one_section.text
    assert [(part["start_seconds"], part["end_seconds"]) for part in one_section.json()["parts"]] == [(7200, 7260)]
    path = f"/tasks/batches/{batch['batch_id']}"
    assert (await client.get(path, headers=_headers_for(str(uuid4())))).status_code == 404
    task_id = batch["parts"][0]["task_id"]
    failed_part = batch["parts"][1]["task_id"]
    await TaskRepository.update_task_status(db_session, task_id, "completed", progress=100)
    await TaskRepository.update_task_status(db_session, failed_part, "error", progress=0)
    progress = (await client.get(path, headers=headers)).json()
    assert progress["status"] == "partially_failed"
    assert progress["progress"] == 18

    retried = await client.post(f"{path}/retry", json={"task_id": failed_part}, headers=headers)
    assert retried.status_code == 200, retried.text
    cancelled = await client.post(f"{path}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert [part["status"] for part in cancelled.json()["parts"]] == ["completed", *(["cancelled"] * 5)]
    assert (await client.post(f"/tasks/{failed_part}/resume", headers=headers)).status_code == 409

    assert (await db_session.execute(text(
        "SELECT count(DISTINCT source_id) FROM tasks WHERE batch_id = :batch"
    ), {"batch": batch["batch_id"]})).scalar_one() == 1


@pytest.mark.asyncio
async def test_hosted_batch_charges_each_part_once_and_reuses_refunded_rows(client, app, db_session, monkeypatch, feature_flag):
    user_id = str(uuid4())
    await create_user(db_session, user_id=user_id, plan="scale", subscription_status="active")
    app.state.config.monetization_enabled = True
    app.state.config.scale_youtube_max_video_duration = 10800
    app.state.config.max_source_part_duration_seconds = 5400
    headers = {**_headers_for(user_id), "Idempotency-Key": "paid-long-vod"}
    await feature_flag("dynamic_edits", web_enabled=True)

    async def preflight(*_args):
        return {"duration": 5700, "title": "Paid demo recording"}

    monkeypatch.setattr(tasks, "_preflight_stream_source", preflight)
    body = {
        "source": {"url": "https://www.twitch.tv/videos/100654329"},
        "source_processing": {"mode": "split_full_source", "part_size_seconds": 5400},
        "edit_style": {"intensity": "bold", "music": False},
    }
    created = await client.post("/tasks/", json=body, headers=headers)
    assert created.status_code == 200, created.text
    batch = created.json()
    failed = batch["parts"][1]["task_id"]

    styles = (await db_session.execute(
        text("SELECT edit_style FROM tasks WHERE batch_id = :batch"),
        {"batch": batch["batch_id"]},
    )).scalars().all()
    assert styles == [body["edit_style"]] * 2

    async def ledger():
        return (await db_session.execute(text("""
            SELECT minutes, refunded_at IS NULL AS charged FROM minute_usage_events
            WHERE user_id = :user ORDER BY minutes DESC
        """), {"user": user_id})).all()

    assert await ledger() == [(90, True), (5, True)]
    assert (await client.post("/tasks/", json=body, headers=headers)).json()["batch_id"] == batch["batch_id"]
    await TaskRepository.update_task_status(db_session, failed, "error", progress=0)
    assert await ledger() == [(90, True), (5, False)]
    retried = await client.post(f"/tasks/batches/{batch['batch_id']}/retry", json={"task_id": failed}, headers=headers)
    assert retried.status_code == 200, retried.text
    assert await ledger() == [(90, True), (5, True)]


@pytest.mark.asyncio
async def test_regenerating_a_part_preserves_the_previous_batch(client, app, db_session, monkeypatch, feature_flag):
    owner, stranger = str(uuid4()), str(uuid4())
    await create_user(db_session, user_id=owner, plan="scale", subscription_status="active")
    await create_user(db_session, user_id=stranger)
    config = app.state.config
    config.monetization_enabled = True
    config.scale_youtube_max_video_duration = 10800
    config.max_source_part_duration_seconds = 5400
    config.max_source_video_duration_seconds = 43200
    config.youtube_shared_batch_transcript = True
    await feature_flag("dynamic_edits", web_enabled=True)

    async def preflight(*_args):
        return {"duration": 7200, "title": "Demo recording"}

    monkeypatch.setattr(tasks, "_preflight_youtube_source", preflight)
    headers = _headers_for(owner)
    created = await client.post("/tasks/", headers={**headers, "Idempotency-Key": "demo-source-batch"}, json={
        "source": {"url": "https://youtu.be/AbCdEfG1234"},
        "source_processing": {"mode": "split_full_source", "part_size_seconds": 3600},
        "edit_style": {"intensity": "bold", "music": False},
        "output_format": "vertical_fit",
        "clip_length": "short",
        "cut_long_pauses": False,
    })
    assert created.status_code == 200, created.text
    batch = created.json()
    assert batch["is_planning"]
    original_id = batch["parts"][1]["task_id"]
    await TaskRepository.update_task_status(db_session, original_id, "completed", progress=100)
    original_clip = await create_clip(db_session, task_id=original_id)
    batch_view = (await client.get(f"/tasks/batches/{batch['batch_id']}", headers=headers)).json()
    assert [part["clips_count"] for part in batch_view["parts"]] == [0, 1]
    path = f"/tasks/batches/{batch['batch_id']}/regenerate"
    headers["Idempotency-Key"] = "demo-regenerate-part"

    assert (await client.post(path, headers=_headers_for(stranger), json={"task_id": original_id})).status_code == 404
    assert (await client.post(path, headers=headers, json={"task_id": batch["parts"][0]["task_id"]})).status_code == 409
    queued = len(app.state.queue_adapter.enqueued_jobs)
    regenerated = await client.post(path, headers=headers, json={"task_id": original_id})
    assert regenerated.status_code == 200, regenerated.text
    result = regenerated.json()
    new_id = result["task_id"]
    assert new_id != original_id
    assert result["batch_id"] != batch["batch_id"]
    assert result["is_planning"] is False
    assert [(p["start_seconds"], p["end_seconds"]) for p in result["parts"]] == [(3600, 7200)]
    assert (await client.post(path, headers=headers, json={"task_id": original_id})).json()["task_id"] == new_id
    assert len(app.state.queue_adapter.enqueued_jobs) == queued + 1

    original = await TaskRepository.get_task_by_id(db_session, original_id)
    new_task = await TaskRepository.get_task_by_id(db_session, new_id)
    assert original["batch_id"] == batch["batch_id"] and original["status"] == "completed"
    assert original["generated_clips_ids"] == [original_clip["id"]]
    assert new_task["edit_style"] == original["edit_style"] and not new_task["generated_clips_ids"]
    metadata = await TaskRepository.load_source_metadata(db_session, new_id)
    assert metadata["reanalyze_part"] is True
    assert metadata["output_format"] == "vertical_fit"
    assert metadata["clip_length"] == "short" and metadata["cut_long_pauses"] is False
    charged = await db_session.scalar(text("SELECT sum(minutes) FROM minute_usage_events WHERE user_id = :user"), {"user": owner})
    assert charged == 180
