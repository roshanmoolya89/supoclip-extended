"""Campaign rule validation happens before anything reaches the database."""

import pytest

from src.services.campaign_service import (
    CampaignError,
    _clean_hashtag_list,
    _validate_platform_overrides,
    _validate_platforms,
    _validate_rules,
)


def test_required_hashtags_are_normalized_and_deduped():
    cleaned = _clean_hashtag_list(
        ["#Summer", "drop", "#summer", "", "DROP", "#Drop2026"], field="required"
    )
    assert cleaned == ["Summer", "drop", "Drop2026"]


def test_hashtag_list_rejects_non_strings():
    with pytest.raises(CampaignError):
        _clean_hashtag_list([1, 2], field="required")


def test_rules_keeps_unknown_keys_and_validates_hashtag_rules():
    rules = _validate_rules(
        {
            "caption_structure": "hook, value, CTA",
            "custom_future_key": {"anything": True},
            "hashtag_rules": {
                "required": ["#A", "#a", "#b"],
                "max_count": 5,
            },
        }
    )
    assert rules["hashtag_rules"]["required"] == ["A", "b"]
    assert rules["custom_future_key"] == {"anything": True}


def test_rules_reject_bad_hashtag_max_count():
    with pytest.raises(CampaignError):
        _validate_rules({"hashtag_rules": {"max_count": 0}})
    with pytest.raises(CampaignError):
        _validate_rules({"hashtag_rules": {"max_count": 999}})


def test_rules_reject_non_text_fields():
    with pytest.raises(CampaignError):
        _validate_rules({"tone": 42})


def test_platform_overrides_accept_expanded_and_custom_platforms():
    overrides = _validate_platform_overrides(
        {
            "youtube": {"caption_structure": "shorter hook", "hashtags": ["#a", "#A"]},
            "x": {"caption_structure": "280 char punchy tweet"},
            "twitter": {"caption_structure": "alias for x"},
            "linkedin": {"title_rules": "Professional post"},
            "newsletter": {"caption_structure": "Longform recap"},
            "instagram": None,
        }
    )
    assert overrides["youtube"]["hashtags"] == ["a"]
    assert overrides["x"]["caption_structure"] == "alias for x"  # normalized twitter to x
    assert overrides["linkedin"]["title_rules"] == "Professional post"
    assert overrides["newsletter"]["caption_structure"] == "Longform recap"
    assert "instagram" not in overrides


def test_platform_overrides_reject_invalid_platform_slug():
    with pytest.raises(CampaignError):
        _validate_platform_overrides({"invalid name with spaces!": {"hashtags": ["#a"]}})
    with pytest.raises(CampaignError):
        _validate_platform_overrides({"oversized_platform_slug_longer_than_20_chars": {"hashtags": ["#a"]}})


def test_platforms_are_validated_and_deduped():
    assert _validate_platforms(["youtube", "instagram", "youtube", "x", "twitter", "linkedin", "threads", "facebook", "newsletter"]) == [
        "youtube", "instagram", "x", "linkedin", "threads", "facebook", "newsletter"
    ]
    with pytest.raises(CampaignError):
        _validate_platforms(["invalid name!"])
    with pytest.raises(CampaignError):
        _validate_platforms(["a" * 25])


@pytest.mark.asyncio
async def test_extract_rules_rejects_empty_brief():
    from unittest.mock import AsyncMock
    from src.services.campaign_service import CampaignService

    service = CampaignService(AsyncMock())
    with pytest.raises(CampaignError) as exc:
        await service.extract_rules_from_brief("")
    assert "Brief text cannot be empty" in str(exc.value)


@pytest.mark.asyncio
async def test_extract_rules_rejects_oversized_brief():
    from unittest.mock import AsyncMock
    from src.services.campaign_service import CampaignService

    service = CampaignService(AsyncMock())
    with pytest.raises(CampaignError) as exc:
        await service.extract_rules_from_brief("a" * 50001)
    assert "too long" in str(exc.value)


@pytest.mark.asyncio
async def test_extract_rules_parses_cleanly_with_mock_extractor():
    from unittest.mock import AsyncMock
    from src.services.campaign_service import (
        CampaignService,
        ExtractedCampaignRules,
        ExtractedHashtagRules,
        ExtractedPlatformOverride,
    )

    db = AsyncMock()
    service = CampaignService(db)

    mock_result = ExtractedCampaignRules(
        name="MISFITZ × Clipping Collective",
        description="Clipping campaign for approved MISFITZ creators",
        platforms=["tiktok", "instagram", "youtube", "x"],
        caption_structure="Hook -> talking point -> CTA",
        title_rules="Short hook under 50 chars",
        credits_line="Clip from {{mention.platform}}. Follow @antihero_studios",
        mention_policy="Credit creator and Antihero Studios",
        tone="High-energy gaming hype",
        topics_to_avoid="No Brawl Stars logos, no personal gameplay",
        hashtag_rules=ExtractedHashtagRules(
            required=["ad", "MISFITZ"],
            optional=["gaming"],
            max_count=2,
        ),
        platform_overrides={
            "tiktok": ExtractedPlatformOverride(
                credits_line="Clip from {{mention.tiktok}}. Follow @antihero_studios",
                hashtags=["ad", "MISFITZ"],
            ),
            "x": ExtractedPlatformOverride(
                credits_line="Clip from {{mention.x}}",
            ),
            "invalid platform!": ExtractedPlatformOverride(),
        },
    )

    mock_extractor = AsyncMock(return_value=mock_result)
    result = await service.extract_rules_from_brief("sample brief", extractor=mock_extractor)

    assert result["name"] == "MISFITZ × Clipping Collective"
    assert result["description"] == "Clipping campaign for approved MISFITZ creators"
    # "x" is supported as an expanded campaign platform
    assert set(result["platforms"]) == {"tiktok", "instagram", "youtube", "x"}
    assert result["rules"]["caption_structure"] == "Hook -> talking point -> CTA"
    assert result["rules"]["topics_to_avoid"] == "No Brawl Stars logos, no personal gameplay"
    assert result["rules"]["hashtag_rules"]["required"] == ["ad", "MISFITZ"]
    assert result["rules"]["hashtag_rules"]["max_count"] == 2
    # Valid platforms kept in platform_overrides
    assert "tiktok" in result["platform_overrides"]
    assert "x" in result["platform_overrides"]
    assert "invalid platform!" not in result["platform_overrides"]


def test_video_and_subtitle_rules_validation():
    rules = _validate_rules(
        {
            "video_rules": {
                "output_format": "vertical_fit",
                "clip_length": "campaign",
                "instructions": "Clip only funny moments",
                "creator_overlay": "misfitz",
            },
            "subtitle_rules": {
                "caption_template": "misfitz_campaign",
                "font_family": "Montserrat",
                "font_size": 24,
                "font_color": "#FFDD00",
            },
        }
    )
    assert rules["video_rules"]["output_format"] == "vertical_fit"
    assert rules["video_rules"]["clip_length"] == "campaign"
    assert rules["video_rules"]["instructions"] == "Clip only funny moments"
    assert rules["video_rules"]["creator_overlay"] == "misfitz"
    assert rules["subtitle_rules"]["caption_template"] == "misfitz_campaign"
    assert rules["subtitle_rules"]["font_size"] == 24
    assert rules["subtitle_rules"]["font_color"] == "#FFDD00"


def test_video_rules_rejects_invalid_values():
    with pytest.raises(CampaignError):
        _validate_rules({"video_rules": {"output_format": "invalid_format"}})
    with pytest.raises(CampaignError):
        _validate_rules({"video_rules": {"clip_length": "invalid_length"}})
    with pytest.raises(CampaignError):
        _validate_rules({"subtitle_rules": {"font_size": 999}})


@pytest.mark.asyncio
async def test_extract_rules_api_route(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from src.api.routes import campaigns
    from src.database import get_db

    monkeypatch.setattr("src.api.routes.campaigns._user_id", AsyncMock(return_value="user-1"))

    mock_service = MagicMock()
    mock_service.extract_rules_from_brief = AsyncMock(
        return_value={"name": "Extracted Campaign", "platforms": ["youtube"], "rules": {}}
    )
    monkeypatch.setattr(campaigns, "_service", lambda db: mock_service)

    app = FastAPI()
    app.include_router(campaigns.router)
    app.dependency_overrides[get_db] = lambda: AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        resp = await http.post("/campaigns/extract-rules", json={"text": "raw brief text"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["extracted"]["name"] == "Extracted Campaign"
        mock_service.extract_rules_from_brief.assert_awaited_once_with("raw brief text")


@pytest.mark.asyncio
async def test_resolve_task_campaign_omitted_returns_default(monkeypatch):
    from unittest.mock import AsyncMock
    from src.api.routes.tasks import _resolve_task_campaign
    from src.services.campaign_service import CampaignService

    db = AsyncMock()
    monkeypatch.setattr(
        CampaignService,
        "get_default_campaign",
        AsyncMock(return_value={"id": "camp-default", "name": "Default"}),
    )

    # When campaign_id is absent from payload, fall back to default
    resolved = await _resolve_task_campaign(db, "user-1", None, has_campaign_field=False)
    assert resolved == "camp-default"

    # When no default exists, returns None
    monkeypatch.setattr(
        CampaignService,
        "get_default_campaign",
        AsyncMock(return_value=None),
    )
    resolved_none = await _resolve_task_campaign(db, "user-1", None, has_campaign_field=False)
    assert resolved_none is None


@pytest.mark.asyncio
async def test_resolve_task_campaign_explicit_null_opts_out(monkeypatch):
    from unittest.mock import AsyncMock
    from src.api.routes.tasks import _resolve_task_campaign
    from src.services.campaign_service import CampaignService

    db = AsyncMock()
    # User has an active default campaign
    get_default = AsyncMock(return_value={"id": "camp-default", "name": "Default"})
    monkeypatch.setattr(CampaignService, "get_default_campaign", get_default)

    # Explicit null payload {"campaign_id": null} MUST return None (opt out!)
    resolved = await _resolve_task_campaign(db, "user-1", None, has_campaign_field=True)
    assert resolved is None
    # get_default_campaign should not even be called
    get_default.assert_not_called()


@pytest.mark.asyncio
async def test_resolve_task_campaign_valid_id(monkeypatch):
    from unittest.mock import AsyncMock
    from src.api.routes.tasks import _resolve_task_campaign
    from src.services.campaign_service import CampaignService

    db = AsyncMock()
    monkeypatch.setattr(
        CampaignService,
        "get_campaign",
        AsyncMock(return_value={"id": "camp-123", "name": "Custom"}),
    )

    resolved = await _resolve_task_campaign(db, "user-1", "camp-123", has_campaign_field=True)
    assert resolved == "camp-123"


@pytest.mark.asyncio
async def test_resolve_task_campaign_validation_errors(monkeypatch):
    from unittest.mock import AsyncMock
    from fastapi import HTTPException
    from src.api.routes.tasks import _resolve_task_campaign
    from src.services.campaign_service import CampaignError, CampaignService

    db = AsyncMock()

    # Empty string -> 422
    with pytest.raises(HTTPException) as exc_info:
        await _resolve_task_campaign(db, "user-1", "", has_campaign_field=True)
    assert exc_info.value.status_code == 422

    # Whitespace only -> 422
    with pytest.raises(HTTPException) as exc_info:
        await _resolve_task_campaign(db, "user-1", "   ", has_campaign_field=True)
    assert exc_info.value.status_code == 422

    # Non-string -> 422
    with pytest.raises(HTTPException) as exc_info:
        await _resolve_task_campaign(db, "user-1", 12345, has_campaign_field=True)
    assert exc_info.value.status_code == 422

    # Campaign not found -> 404
    from src.services.campaign_service import CampaignNotFound
    monkeypatch.setattr(
        CampaignService,
        "get_campaign",
        AsyncMock(side_effect=CampaignNotFound("Campaign not found")),
    )
    with pytest.raises(HTTPException) as exc_info:
        await _resolve_task_campaign(db, "user-1", "camp-nonexistent", has_campaign_field=True)
    assert exc_info.value.status_code == 404
