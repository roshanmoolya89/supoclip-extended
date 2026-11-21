"""Integration tests for campaign-level analytics and performance aggregation."""

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.repositories.campaign_repository import CampaignRepository
from src.repositories.social_repository import SocialRepository
from tests.fixtures.factories import create_clip, create_source, create_task, create_user


@pytest.fixture
async def campaign_analytics_setup(app, client, db_session, auth_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(app.state.config, "social_publishing_access", "all")
    await create_user(db_session, user_id="user-1")

    # Create a campaign
    campaign = await CampaignRepository.create_campaign(
        db_session,
        user_id="user-1",
        name="Growth Campaign 2026",
        description="Scaling video reach",
        is_default=True,
        rules={"hashtag_rules": {"required": ["growth"]}},
        platform_overrides={},
        platforms=["youtube", "tiktok", "instagram"],
    )

    source = await create_source(db_session)
    task1 = await create_task(db_session, user_id="user-1", source_id=source["id"])
    task2 = await create_task(db_session, user_id="user-1", source_id=source["id"])
    clip1 = await create_clip(db_session, task_id=task1["id"])
    clip2 = await create_clip(db_session, task_id=task2["id"])

    # Create published posts linked to the campaign
    post1_id = str(uuid4())
    post2_id = str(uuid4())
    post_unassigned_id = str(uuid4())

    now = datetime.now(timezone.utc)

    # Post 1 (YouTube, in campaign)
    await db_session.execute(
        text(
            """
            INSERT INTO social_posts (
                id, user_id, task_id, clip_id, campaign_id, provider, status,
                title, hook_type, hook_title, clip_duration, virality_score,
                published_at, last_metrics_at, metrics, created_at, updated_at
            )
            VALUES (
                :id, 'user-1', :task_id, :clip_id, :campaign_id, 'youtube', 'published',
                'YouTube Reel 1', 'question', 'How to scale faster?', 25.0, 85,
                :published_at, :last_metrics_at, CAST(:metrics AS jsonb), NOW(), NOW()
            )
            """
        ),
        {
            "id": post1_id,
            "task_id": task1["id"],
            "clip_id": clip1["id"],
            "campaign_id": campaign["id"],
            "published_at": now - timedelta(days=2),
            "last_metrics_at": now,
            "metrics": json.dumps({"views": 1000, "likes": 50, "comments": 10, "shares": 5}),
        },
    )

    # Post 2 (TikTok, in campaign)
    await db_session.execute(
        text(
            """
            INSERT INTO social_posts (
                id, user_id, task_id, clip_id, campaign_id, provider, status,
                title, hook_type, hook_title, clip_duration, virality_score,
                published_at, last_metrics_at, metrics, created_at, updated_at
            )
            VALUES (
                :id, 'user-1', :task_id, :clip_id, :campaign_id, 'tiktok', 'published',
                'TikTok Reel 1', 'statement', 'You need this strategy', 18.0, 92,
                :published_at, :last_metrics_at, CAST(:metrics AS jsonb), NOW(), NOW()
            )
            """
        ),
        {
            "id": post2_id,
            "task_id": task2["id"],
            "clip_id": clip2["id"],
            "campaign_id": campaign["id"],
            "published_at": now - timedelta(days=1),
            "last_metrics_at": now,
            "metrics": json.dumps({"views": 2000, "likes": 150, "comments": 30, "shares": 20}),
        },
    )

    # Post 3 (Instagram, unassigned / no campaign)
    await db_session.execute(
        text(
            """
            INSERT INTO social_posts (
                id, user_id, task_id, clip_id, campaign_id, provider, status,
                title, hook_type, hook_title, clip_duration, virality_score,
                published_at, last_metrics_at, metrics, created_at, updated_at
            )
            VALUES (
                :id, 'user-1', :task_id, :clip_id, NULL, 'instagram', 'published',
                'Insta Clip', 'story', 'A story to remember', 30.0, 75,
                :published_at, :last_metrics_at, CAST(:metrics AS jsonb), NOW(), NOW()
            )
            """
        ),
        {
            "id": post_unassigned_id,
            "task_id": task1["id"],
            "clip_id": clip1["id"],
            "published_at": now - timedelta(hours=5),
            "last_metrics_at": now,
            "metrics": json.dumps({"views": 500, "likes": 20, "comments": 5, "shares": 2}),
        },
    )

    # Add metrics snapshots for timeseries
    await db_session.execute(
        text(
            """
            INSERT INTO social_post_metrics (id, post_id, captured_at, views, likes, comments, shares)
            VALUES
                (:id1, :post1, :cap1, 1000, 50, 10, 5),
                (:id2, :post2, :cap2, 2000, 150, 30, 20),
                (:id3, :post3, :cap3, 500, 20, 5, 2)
            """
        ),
        {
            "id1": str(uuid4()), "post1": post1_id, "cap1": now - timedelta(days=1),
            "id2": str(uuid4()), "post2": post2_id, "cap2": now - timedelta(hours=12),
            "id3": str(uuid4()), "post3": post_unassigned_id, "cap3": now - timedelta(hours=2),
        },
    )
    await db_session.commit()

    return {
        "campaign": campaign,
        "post1_id": post1_id,
        "post2_id": post2_id,
        "post_unassigned_id": post_unassigned_id,
    }


@pytest.mark.asyncio
async def test_campaign_analytics_endpoints(campaign_analytics_setup, client, auth_headers):
    setup = campaign_analytics_setup
    campaign = setup["campaign"]

    # 1. Overview across all user campaigns: GET /campaigns/analytics
    overview_resp = await client.get("/campaigns/analytics", headers=auth_headers)
    assert overview_resp.status_code == 200
    campaigns = overview_resp.json()["campaigns"]
    assert len(campaigns) == 2  # Growth Campaign + Unassigned

    growth = next(c for c in campaigns if c["campaign_id"] == campaign["id"])
    assert growth["campaign_name"] == "Growth Campaign 2026"
    assert growth["posts"] == 2
    assert growth["measured_posts"] == 2
    assert growth["total_views"] == 3000.0
    assert growth["total_likes"] == 200.0
    assert growth["total_comments"] == 40.0
    assert growth["total_shares"] == 25.0
    assert growth["avg_views"] == 1500.0
    assert growth["avg_predicted_score"] == 88.5
    # engagement rate: (65/1000 + 200/2000) / 2 = (0.065 + 0.1) / 2 = 0.0825
    assert abs(growth["avg_engagement_rate"] - 0.0825) < 0.001

    unassigned = next(c for c in campaigns if c["campaign_id"] is None)
    assert unassigned["campaign_name"] == "Unassigned"
    assert unassigned["posts"] == 1
    assert unassigned["total_views"] == 500.0

    # 2. Detailed analytics for single campaign: GET /campaigns/{campaign_id}/analytics
    detail_resp = await client.get(f"/campaigns/{campaign['id']}/analytics", headers=auth_headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["campaign"]["id"] == campaign["id"]
    perf = detail["performance"]
    assert perf["total_published"] == 2
    assert perf["campaign_id"] == campaign["id"]
    assert len(perf["by_provider"]) == 2  # youtube and tiktok
    providers = {p["provider"]: p["total_views"] for p in perf["by_provider"]}
    assert providers["youtube"] == 1000.0
    assert providers["tiktok"] == 2000.0

    # 3. Global performance summary includes by_campaign: GET /social/performance
    global_perf_resp = await client.get("/social/performance", headers=auth_headers)
    assert global_perf_resp.status_code == 200
    global_data = global_perf_resp.json()
    assert global_data["total_published"] == 3
    assert len(global_data["by_campaign"]) == 2

    # 4. Scoped performance summary: GET /social/performance?campaign_id={id}
    scoped_resp = await client.get(f"/social/performance?campaign_id={campaign['id']}", headers=auth_headers)
    assert scoped_resp.status_code == 200
    scoped_data = scoped_resp.json()
    assert scoped_data["total_published"] == 2
    assert scoped_data["campaign_id"] == campaign["id"]

    # 5. Timeseries filtered by campaign: GET /social/performance/timeseries?campaign_id={id}
    timeseries_resp = await client.get(
        f"/social/performance/timeseries?days=7&campaign_id={campaign['id']}",
        headers=auth_headers,
    )
    assert timeseries_resp.status_code == 200
    ts_data = timeseries_resp.json()
    assert ts_data["campaign_id"] == campaign["id"]
    total_ts_views = sum(day["views"] for day in ts_data["days"])
    assert total_ts_views == 3000
