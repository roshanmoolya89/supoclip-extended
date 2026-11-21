"""Platform adapters: handle formats, mention placeholders and content limits."""

from src.services.social_content.platforms import (
    clean_hashtags,
    featured_hashtags,
    find_placeholders,
    fit_content,
    get_platform,
    mention_placeholder,
    normalize_handle,
    resolve_mentions,
)
from src.social.base import build_caption


def test_instagram_handles_follow_instagram_rules():
    assert normalize_handle("instagram", "@roshan_89") == "roshan_89"
    assert normalize_handle("instagram", "https://www.instagram.com/roshan.89/") == "roshan.89"
    assert normalize_handle("instagram", "roshan-89") is None
    assert normalize_handle("instagram", "a" * 31) is None
    assert normalize_handle("instagram", ".roshan") is None
    assert normalize_handle("instagram", "roshan.") is None
    assert normalize_handle("instagram", "ros..han") is None


def test_youtube_handles_follow_youtube_rules():
    assert normalize_handle("youtube", "@Roshan-89") == "Roshan-89"
    assert normalize_handle("youtube", "youtube.com/@roshan.89") == "roshan.89"
    assert normalize_handle("youtube", "ab") is None
    assert normalize_handle("youtube", "roshan@89") is None
    assert normalize_handle("youtube", "youtube.com/channel/UC123") is None


def test_non_strings_and_blanks_are_not_handles():
    assert normalize_handle("instagram", None) is None
    assert normalize_handle("instagram", "  @ ") is None
    assert normalize_handle("youtube", 42) is None


def test_tiktok_uses_dedicated_spec_with_its_handle_rules():
    spec = get_platform("tiktok")
    assert spec.dedicated
    assert spec.hashtag_max == 30
    assert normalize_handle("tiktok", "@roshan_89") == "roshan_89"
    assert normalize_handle("tiktok", "r") is None


def test_unknown_platform_uses_generic_spec():
    spec = get_platform("custom_network")
    assert not spec.dedicated
    assert spec.hashtag_max is None


def test_mentions_resolve_per_platform_with_placeholders():
    creators = [
        {"name": "Roshan", "handles": {"youtube": "roshan-89", "instagram": "roshan_89"}},
        {"name": "Mira", "handles": {"youtube": "mira.makes"}},
    ]
    youtube = resolve_mentions("youtube", creators)
    assert youtube.texts == ["@roshan-89", "@mira.makes"]
    assert youtube.unresolved == []

    instagram = resolve_mentions("instagram", creators)
    assert instagram.mentions == {"Roshan": "@roshan_89", "Mira": None}
    assert instagram.texts == ["@roshan_89", "{{mention.instagram}}"]
    assert instagram.unresolved == ["{{mention.instagram}}"]


def test_invalid_stored_handle_falls_back_to_the_placeholder():
    resolution = resolve_mentions("instagram", [{"name": "X", "handles": {"instagram": "bad handle"}}])
    assert resolution.texts == [mention_placeholder("instagram")]


def test_find_placeholders_dedupes_in_order():
    text = "Thanks {{mention.instagram}} and {{ mention.youtube }} and {{mention.instagram}}"
    assert find_placeholders(text) == ["{{mention.instagram}}", "{{mention.youtube}}"]


def test_clean_hashtags_strips_symbols_and_dedupes():
    assert clean_hashtags(["#Game Dev", "gamedev", "#indie!", "", 3, "#"]) == ["GameDev", "indie"]


def test_instagram_keeps_at_most_30_hashtags():
    fitted = fit_content("instagram", title="ignored", caption="Hi", hashtags=[f"tag{i}" for i in range(35)])
    assert len(fitted.hashtags) == 30
    assert fitted.title is None
    assert fitted.warnings[0]["code"] == "hashtags_trimmed"
    assert fitted.warnings[0]["dropped"] == [f"tag{i}" for i in range(30, 35)]


def test_youtube_reserves_a_slot_for_the_shorts_tag():
    fitted = fit_content("youtube", title="T", caption="Hi", hashtags=[f"tag{i}" for i in range(20)])
    assert len(fitted.hashtags) == 14
    with_shorts = fit_content("youtube", title="T", caption="Hi", hashtags=["Shorts"] + [f"t{i}" for i in range(20)])
    assert len(with_shorts.hashtags) == 15


def test_youtube_featured_hashtags_are_the_first_three():
    assert featured_hashtags("youtube", ["a", "b", "c", "d"]) == ["a", "b", "c"]
    assert featured_hashtags("instagram", ["a", "b"]) == []


def test_youtube_title_is_cleaned_and_trimmed():
    fitted = fit_content("youtube", title="<Big> " + "word " * 40, caption="", hashtags=[])
    codes = [warning["code"] for warning in fitted.warnings]
    assert "title_characters_removed" in codes
    assert "title_trimmed" in codes
    assert len(fitted.title) <= 100
    assert "<" not in fitted.title and not fitted.title.endswith(" ")


def test_youtube_missing_title_is_flagged():
    fitted = fit_content("youtube", title="  ", caption="x", hashtags=[])
    assert fitted.title is None
    assert {"code": "title_missing"} in fitted.warnings


def test_caption_leaves_room_for_the_published_hashtag_line():
    tags = ["alpha", "beta"]
    fitted = fit_content("instagram", title=None, caption="word " * 600, hashtags=tags)
    assert any(warning["code"] == "caption_trimmed" for warning in fitted.warnings)
    published = build_caption(fitted.caption, fitted.hashtags, get_platform("instagram").caption_max)
    assert published.endswith("#alpha #beta")
    assert len(published) <= 2200


def test_trimming_never_cuts_a_placeholder_in_half():
    caption = "x" * 2190 + " {{mention.instagram}}"
    fitted = fit_content("instagram", title=None, caption=caption, hashtags=[])
    assert "{{" not in fitted.caption
    assert len(fitted.caption) <= 2200


def test_short_content_passes_through_unchanged():
    fitted = fit_content("youtube", title="A title", caption="A caption", hashtags=["#one"])
    assert (fitted.title, fitted.caption, fitted.hashtags, fitted.warnings) == ("A title", "A caption", ["one"], [])
