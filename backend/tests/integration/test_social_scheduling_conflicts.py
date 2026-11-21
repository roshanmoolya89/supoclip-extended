"""Integration tests for multi-account campaign scheduling and conflict prevention against PostgreSQL."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.services.social_service import SocialService
from src.social.base import AccountProfile, PublishResult
from tests.fixtures.factories import create_clip, create_source, create_task, create_user
from tests.unit.test_social_service import FakeProvider, FakeQueue


@pytest.fixture
async def scheduling_setup(app, client, db_session, auth_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(app.state.config, "social_publishing_access", "all")
    monkeypatch.setattr(app.state.config, "social_publishing_providers", frozenset({"youtube", "tiktok", "instagram"}))
    monkeypatch.setattr(SocialService, "_ensure_not_paused", AsyncMock())
    monkeypatch.setenv("APP_SETTINGS_ENCRYPTION_KEY", "social-integration-test-key")
    from src.services import social_service

    def get_test_provider(name, config=None):
        p = FakeProvider()
        p.name = name
        p.display_name = f"Fake {name.capitalize()}"
        p.supported_privacy_levels = ("public", "private", "unlisted")
        p.audited = True
        p.query_creator_info = lambda token: {"privacy_level_options": ["PUBLIC_TO_EVERYONE", "SELF_ONLY"]}
        p.fetch_profile = lambda token: AccountProfile(
            external_account_id=f"chan-{name}",
            display_name=f"Channel {name}",
            username=f"chan_{name}",
        )
        return p

    monkeypatch.setattr(social_service, "get_provider", get_test_provider)

    await create_user(db_session, user_id="user-1")
    source = await create_source(db_session)
    task1 = await create_task(db_session, user_id="user-1", source_id=source["id"])
    clip1 = await create_clip(db_session, task_id=task1["id"], clip_order=1)
    clip2 = await create_clip(db_session, task_id=task1["id"], clip_order=2)

    # Create dummy media files
    m1 = tmp_path / "clip1.mp4"
    m2 = tmp_path / "clip2.mp4"
    m1.write_bytes(b"content1")
    m2.write_bytes(b"content2")
    await db_session.execute(
        text("UPDATE generated_clips SET file_path = :path WHERE id = :id"),
        {"path": str(m1), "id": clip1["id"]},
    )
    await db_session.execute(
        text("UPDATE generated_clips SET file_path = :path WHERE id = :id"),
        {"path": str(m2), "id": clip2["id"]},
    )
    await db_session.commit()

    # Connect YouTube account
    start_yt = await client.post("/social/connections/youtube/authorize", headers=auth_headers)
    conn_yt = await client.post(
        "/social/connections/youtube/callback",
        headers=auth_headers,
        json={"code": "good-code", "state": start_yt.json()["state"]},
    )
    yt_account = conn_yt.json()["connection"]

    # Connect TikTok account
    start_tt = await client.post("/social/connections/tiktok/authorize", headers=auth_headers)
    conn_tt = await client.post(
        "/social/connections/tiktok/callback",
        headers=auth_headers,
        json={"code": "good-code", "state": start_tt.json()["state"]},
    )
    tt_account = conn_tt.json()["connection"]

    return {
        "yt_account": yt_account,
        "tt_account": tt_account,
        "clip1": clip1,
        "clip2": clip2,
        "task1": task1,
    }


@pytest.mark.asyncio
async def test_scheduling_conflict_detection_and_auto_resolution(scheduling_setup, client, auth_headers):
    setup = scheduling_setup
    yt_id = setup["yt_account"]["id"]
    clip1_id = setup["clip1"]["id"]
    task1_id = setup["task1"]["id"]

    future_time = (datetime.now(timezone.utc) + timedelta(days=2)).replace(microsecond=0)
    future_iso = future_time.isoformat()

    # 1. Schedule first post on YouTube account
    res1 = await client.post(
        "/social/posts",
        headers=auth_headers,
        json={
            "task_id": task1_id,
            "clip_id": clip1_id,
            "social_account_id": yt_id,
            "title": "Post 1",
            "caption": "Cap 1",
            "scheduled_for": future_iso,
            "privacy_level": "private",
        },
    )
    assert res1.status_code == 200
    p1 = res1.json()["post"]
    assert p1["status"] == "scheduled"

    # 2. Check conflicts endpoint: GET /social/schedule/check-conflicts
    check_resp = await client.get(
        "/social/schedule/check-conflicts",
        params={"social_account_id": yt_id, "scheduled_for": future_iso},
        headers=auth_headers,
    )
    assert check_resp.status_code == 200
    check_data = check_resp.json()
    assert check_data["has_conflict"] is True
    assert len(check_data["conflicting_posts"]) == 1
    assert check_data["suggested_slot"] is not None

    # 3. Schedule second post with auto_resolve_conflicts=False -> expect 409 Conflict
    conflict_time = (future_time + timedelta(seconds=60)).isoformat()
    res2_fail = await client.post(
        "/social/posts",
        headers=auth_headers,
        json={
            "task_id": task1_id,
            "clip_id": clip1_id,
            "social_account_id": yt_id,
            "title": "Post 2 Colliding",
            "caption": "Cap 2",
            "scheduled_for": conflict_time,
            "privacy_level": "private",
            "auto_resolve_conflicts": False,
        },
    )
    assert res2_fail.status_code == 409
    assert "conflict" in res2_fail.json()["detail"].lower()

    # 4. Schedule second post with auto_resolve_conflicts=True -> automatically resolves to future_time + 300s
    res2_ok = await client.post(
        "/social/posts",
        headers=auth_headers,
        json={
            "task_id": task1_id,
            "clip_id": clip1_id,
            "social_account_id": yt_id,
            "title": "Post 2 Resolved",
            "caption": "Cap 2",
            "scheduled_for": conflict_time,
            "privacy_level": "private",
            "auto_resolve_conflicts": True,
            "conflict_buffer_seconds": 300,
        },
    )
    assert res2_ok.status_code == 200
    p2 = res2_ok.json()["post"]
    assert p2["status"] == "scheduled"
    p2_dt = datetime.fromisoformat(p2["scheduled_for"].replace("Z", "+00:00"))
    p1_dt = datetime.fromisoformat(p1["scheduled_for"].replace("Z", "+00:00"))
    assert p2_dt >= p1_dt + timedelta(seconds=300)


@pytest.mark.asyncio
async def test_batch_schedule_per_account_stagger(scheduling_setup, client, auth_headers):
    setup = scheduling_setup
    yt_id = setup["yt_account"]["id"]
    tt_id = setup["tt_account"]["id"]
    clip1_id = setup["clip1"]["id"]
    clip2_id = setup["clip2"]["id"]
    task1_id = setup["task1"]["id"]

    base_time = (datetime.now(timezone.utc) + timedelta(days=5)).replace(microsecond=0)
    base_iso = base_time.isoformat()

    items = [
        {"clip_id": clip1_id, "social_account_id": yt_id, "title": "YT 1", "caption": "Cap", "scheduled_for": base_iso, "privacy_level": "private"},
        {"clip_id": clip1_id, "social_account_id": tt_id, "title": "TT 1", "caption": "Cap", "scheduled_for": base_iso, "privacy_level": "private"},
        {"clip_id": clip2_id, "social_account_id": yt_id, "title": "YT 2", "caption": "Cap", "scheduled_for": base_iso, "privacy_level": "private"},
        {"clip_id": clip2_id, "social_account_id": tt_id, "title": "TT 2", "caption": "Cap", "scheduled_for": base_iso, "privacy_level": "private"},
    ]

    res = await client.post(
        "/social/posts/batch",
        headers=auth_headers,
        json={
            "task_id": task1_id,
            "stagger_seconds": 600,
            "stagger_mode": "per_account",
            "posts": items,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["accepted"]) == 4

    posts_by_account = {}
    for entry in data["accepted"]:
        p = entry["post"]
        posts_by_account.setdefault(p["social_account_id"], []).append(p)

    # YouTube: first post at base_time, second at base_time + 600s
    yt_posts = posts_by_account[yt_id]
    yt1_dt = datetime.fromisoformat(yt_posts[0]["scheduled_for"].replace("Z", "+00:00"))
    yt2_dt = datetime.fromisoformat(yt_posts[1]["scheduled_for"].replace("Z", "+00:00"))
    assert yt2_dt == yt1_dt + timedelta(seconds=600)

    # TikTok: first post at base_time, second at base_time + 600s
    tt_posts = posts_by_account[tt_id]
    tt1_dt = datetime.fromisoformat(tt_posts[0]["scheduled_for"].replace("Z", "+00:00"))
    tt2_dt = datetime.fromisoformat(tt_posts[1]["scheduled_for"].replace("Z", "+00:00"))
    assert tt2_dt == tt1_dt + timedelta(seconds=600)

    # Both accounts start at the same base time in per_account mode
    assert yt1_dt == tt1_dt
