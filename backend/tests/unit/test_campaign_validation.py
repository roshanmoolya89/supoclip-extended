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


def test_platform_overrides_only_accept_known_platforms():
    overrides = _validate_platform_overrides(
        {
            "youtube": {"caption_structure": "shorter hook", "hashtags": ["#a", "#A"]},
            "instagram": None,
        }
    )
    assert overrides["youtube"]["hashtags"] == ["a"]
    assert "instagram" not in overrides


def test_platform_overrides_reject_unknown_platform():
    with pytest.raises(CampaignError):
        _validate_platform_overrides({"myspace": {"hashtags": ["#a"]}})


def test_platforms_are_validated_and_deduped():
    assert _validate_platforms(["youtube", "instagram", "youtube"]) == ["youtube", "instagram"]
    with pytest.raises(CampaignError):
        _validate_platforms(["facebook"])
