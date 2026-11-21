"""Unit tests for campaign analytics service methods and API aggregation."""

from unittest.mock import AsyncMock, patch
import pytest

from src.services.campaign_service import CampaignError, CampaignService


@pytest.mark.asyncio
async def test_get_campaign_analytics_returns_campaign_and_performance():
    mock_db = AsyncMock()
    service = CampaignService(mock_db)

    campaign_data = {
        "id": "c123",
        "user_id": "user-1",
        "name": "Spring Launch",
        "description": "Promo campaign",
        "is_default": True,
        "rules": {},
        "platforms": ["youtube", "tiktok"],
    }
    perf_summary = {
        "campaign_id": "c123",
        "total_published": 5,
        "measured_posts": 4,
        "by_provider": [{"provider": "youtube", "posts": 3, "total_views": 1500}],
        "by_hook_type": [{"hook_type": "question", "posts": 3}],
        "by_duration": [],
        "by_campaign": [],
        "top_posts": [],
        "min_posts_for_personalization": 3,
        "personalization_active": True,
    }

    with patch.object(CampaignService, "get_campaign", AsyncMock(return_value=campaign_data)):
        with patch("src.services.social_service.SocialService.get_performance_summary", AsyncMock(return_value=perf_summary)):
            result = await service.get_campaign_analytics("user-1", "c123")
            assert result["campaign"]["name"] == "Spring Launch"
            assert result["performance"]["total_published"] == 5
            assert result["performance"]["campaign_id"] == "c123"


@pytest.mark.asyncio
async def test_get_campaign_analytics_rejects_missing_or_unowned_campaign():
    mock_db = AsyncMock()
    service = CampaignService(mock_db)

    with patch.object(CampaignService, "get_campaign", AsyncMock(side_effect=CampaignError("Campaign not found"))):
        with pytest.raises(CampaignError, match="Campaign not found"):
            await service.get_campaign_analytics("user-1", "non-existent")


@pytest.mark.asyncio
async def test_get_campaigns_analytics_overview():
    mock_db = AsyncMock()
    service = CampaignService(mock_db)

    campaign_rows = [
        {
            "campaign_id": "c1",
            "campaign_name": "Summer Drop",
            "is_default": True,
            "posts": 10,
            "measured_posts": 8,
            "total_views": 50000,
            "avg_views": 5000,
            "median_views": 4200,
            "total_likes": 2500,
            "total_comments": 300,
            "total_shares": 120,
            "avg_predicted_score": 85.5,
            "avg_engagement_rate": 0.058,
        },
        {
            "campaign_id": None,
            "campaign_name": "Unassigned",
            "is_default": False,
            "posts": 2,
            "measured_posts": 2,
            "total_views": 3000,
            "avg_views": 1500,
            "median_views": 1500,
            "total_likes": 100,
            "total_comments": 10,
            "total_shares": 5,
            "avg_predicted_score": 70.0,
            "avg_engagement_rate": 0.038,
        },
    ]

    with patch("src.repositories.social_repository.SocialRepository.get_performance_by_campaign", AsyncMock(return_value=campaign_rows)):
        result = await service.get_campaigns_analytics_overview("user-1")
        assert "campaigns" in result
        assert len(result["campaigns"]) == 2
        assert result["campaigns"][0]["campaign_name"] == "Summer Drop"
        assert result["campaigns"][0]["posts"] == 10
        assert result["campaigns"][1]["campaign_name"] == "Unassigned"
