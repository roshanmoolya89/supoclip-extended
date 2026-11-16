"""Per-platform rules for generated post content.

Each adapter knows how a platform formats a creator mention, what a valid
handle looks like, and the title, caption and hashtag limits. YouTube and
Instagram have dedicated specs. Every other provider (TikTok today) uses the
generic spec, which only enforces the caption limit.

The content generator writes ``{{mention.<provider>}}`` wherever it has no
handle for that platform, and lists the token in ``unresolved`` so the review
screen can ask for it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional

from ...social.base import build_caption
from ...social.instagram import CAPTION_MAX_LENGTH as INSTAGRAM_CAPTION_MAX
from ...social.tiktok import TITLE_MAX_LENGTH as TIKTOK_CAPTION_MAX
from ...social.youtube import (
    DESCRIPTION_MAX_LENGTH as YOUTUBE_DESCRIPTION_MAX,
    TITLE_MAX_LENGTH as YOUTUBE_TITLE_MAX,
)

PLACEHOLDER_RE = re.compile(r"\{\{\s*mention\.([a-z0-9_-]+)\s*\}\}")
_HASHTAG_JUNK_RE = re.compile(r"[^\w]", re.UNICODE)
# Profile URLs people paste or read out, e.g. instagram.com/roshan_89 or youtube.com/@roshan.
_PROFILE_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.|m\.)?(?:instagram\.com|youtube\.com|tiktok\.com|x\.com|twitter\.com|linkedin\.com/in|threads\.net|facebook\.com)/@?",
    re.IGNORECASE,
)

BUILTIN_CAMPAIGN_PLATFORMS = (
    "youtube",
    "tiktok",
    "instagram",
    "x",
    "linkedin",
    "threads",
    "facebook",
)
PLATFORM_SLUG_RE = re.compile(r"^[a-z0-9_-]{1,20}$")


def normalize_platform_name(name: str) -> str:
    cleaned = (name or "").strip().lower()
    if cleaned in ("twitter", "twitter/x", "x/twitter"):
        return "x"
    return cleaned


def is_valid_platform(platform: str) -> bool:
    norm = normalize_platform_name(platform)
    return bool(norm in BUILTIN_CAMPAIGN_PLATFORMS or PLATFORM_SLUG_RE.match(norm))


@dataclass(frozen=True)
class PlatformSpec:
    provider: str
    caption_max: int
    # None: the platform has no separate title (the caption is the post text).
    title_max: Optional[int] = None
    # None: no hard hashtag limit beyond the caption length.
    hashtag_max: Optional[int] = None
    # Hashtags the platform shows prominently (YouTube: the first 3 above the title).
    featured_hashtags: int = 0
    # Hashtags the publisher adds by itself and that count toward hashtag_max.
    auto_hashtags: tuple[str, ...] = ()
    handle_re: Optional[re.Pattern] = None
    # Characters the platform rejects in titles and descriptions.
    forbidden_chars: str = ""
    dedicated: bool = True


YOUTUBE = PlatformSpec(
    provider="youtube",
    caption_max=YOUTUBE_DESCRIPTION_MAX,
    title_max=YOUTUBE_TITLE_MAX,
    # More than 15 and YouTube ignores every hashtag on the video.
    hashtag_max=15,
    featured_hashtags=3,
    # The YouTube publisher appends #Shorts when it is missing.
    auto_hashtags=("Shorts",),
    # 3-30 letters, digits, underscores, hyphens and periods.
    handle_re=re.compile(r"^[A-Za-z0-9_.\-]{3,30}$"),
    # The Data API rejects angle brackets in titles and descriptions.
    forbidden_chars="<>",
)

INSTAGRAM = PlatformSpec(
    provider="instagram",
    caption_max=INSTAGRAM_CAPTION_MAX,
    hashtag_max=30,
    # Letters, digits, periods and underscores, at most 30. No leading,
    # trailing or doubled period.
    handle_re=re.compile(r"^(?!\.)(?!.*\.\.)(?!.*\.$)[A-Za-z0-9._]{1,30}$"),
)

TIKTOK = PlatformSpec(
    provider="tiktok",
    caption_max=TIKTOK_CAPTION_MAX,
    hashtag_max=30,
    handle_re=re.compile(r"^(?!.*\.$)[A-Za-z0-9._]{2,24}$"),
)

X_TWITTER = PlatformSpec(
    provider="x",
    caption_max=280,
    hashtag_max=5,
    handle_re=re.compile(r"^[A-Za-z0-9_]{1,15}$"),
)

LINKEDIN = PlatformSpec(
    provider="linkedin",
    caption_max=3000,
    hashtag_max=5,
    handle_re=re.compile(r"^[A-Za-z0-9\-]{3,100}$"),
)

THREADS = PlatformSpec(
    provider="threads",
    caption_max=500,
    hashtag_max=10,
    handle_re=re.compile(r"^(?!\.)(?!.*\.\.)(?!.*\.$)[A-Za-z0-9._]{1,30}$"),
)

FACEBOOK = PlatformSpec(
    provider="facebook",
    caption_max=63206,
    title_max=255,
    hashtag_max=30,
    handle_re=re.compile(r"^[A-Za-z0-9.]{5,50}$"),
)

GENERIC = PlatformSpec(provider="generic", caption_max=TIKTOK_CAPTION_MAX, dedicated=False)

_TIKTOK_HANDLE_RE = TIKTOK.handle_re

_SPECS: Dict[str, PlatformSpec] = {
    "youtube": YOUTUBE,
    "instagram": INSTAGRAM,
    "tiktok": TIKTOK,
    "x": X_TWITTER,
    "twitter": X_TWITTER,
    "linkedin": LINKEDIN,
    "threads": THREADS,
    "facebook": FACEBOOK,
}


def get_platform(provider: str) -> PlatformSpec:
    """The dedicated spec, or the generic one carrying the provider's name."""
    norm = normalize_platform_name(provider)
    spec = _SPECS.get(norm)
    if spec is not None:
        return spec
    return PlatformSpec(
        provider=norm,
        caption_max=GENERIC.caption_max,
        handle_re=None,
        dedicated=False,
    )


def mention_placeholder(provider: str) -> str:
    return "{{mention.%s}}" % provider


def find_placeholders(text: str) -> List[str]:
    """Unresolved mention tokens in ``text``, in order, without duplicates."""
    found: List[str] = []
    for match in PLACEHOLDER_RE.finditer(text or ""):
        token = mention_placeholder(match.group(1))
        if token not in found:
            found.append(token)
    return found


def normalize_handle(provider: str, raw: Any) -> Optional[str]:
    """A bare handle (no ``@``) valid on ``provider``, or None."""
    if not isinstance(raw, str):
        return None
    value = _PROFILE_URL_RE.sub("", raw.strip())
    value = value.split("?", 1)[0].strip().strip("/").lstrip("@").strip()
    if not value:
        return None
    pattern = get_platform(provider).handle_re
    if pattern is None:
        # Unknown platforms: anything without whitespace or another @.
        return value if re.fullmatch(r"[^\s@]{1,64}", value) else None
    return value if pattern.fullmatch(value) else None


def format_mention(provider: str, handle: str) -> str:
    """How a handle is written in a post: ``@handle`` on every supported platform."""
    return f"@{handle}"


@dataclass
class MentionResolution:
    # Creator name -> formatted mention, or None when no handle is known.
    mentions: Dict[str, Optional[str]]
    # Mention text per creator: the formatted mention or the placeholder.
    texts: List[str]
    unresolved: List[str]


def resolve_mentions(provider: str, creators: Iterable[Mapping[str, Any]]) -> MentionResolution:
    """Mentions for every creator on one platform, with placeholders where unknown."""
    mentions: Dict[str, Optional[str]] = {}
    texts: List[str] = []
    unresolved: List[str] = []
    for creator in creators:
        name = str(creator.get("name") or "").strip()
        handles = creator.get("handles") or {}
        handle = normalize_handle(provider, handles.get(provider)) if isinstance(handles, Mapping) else None
        if handle:
            mention: Optional[str] = format_mention(provider, handle)
            texts.append(mention)
        else:
            mention = None
            token = mention_placeholder(provider)
            texts.append(token)
            if token not in unresolved:
                unresolved.append(token)
        if name:
            mentions[name] = mention
    return MentionResolution(mentions=mentions, texts=texts, unresolved=unresolved)


def clean_hashtags(tags: Iterable[Any]) -> List[str]:
    """Bare hashtags (no ``#``), without spaces or punctuation, deduplicated case-insensitively."""
    cleaned: List[str] = []
    seen: set[str] = set()
    for tag in tags:
        if not isinstance(tag, str):
            continue
        value = _HASHTAG_JUNK_RE.sub("", tag.strip().lstrip("#"))
        if not value or value.lower() in seen:
            continue
        seen.add(value.lower())
        cleaned.append(value)
    return cleaned


@dataclass
class FittedContent:
    title: Optional[str]
    caption: str
    hashtags: List[str]
    warnings: List[Dict[str, Any]]


def _warning(code: str, **details: Any) -> Dict[str, Any]:
    return {"code": code, **details}


def _strip_forbidden(text: str, chars: str) -> str:
    return text.translate({ord(char): None for char in chars}) if chars else text


def fit_content(
    provider: str,
    *,
    title: Optional[str],
    caption: str,
    hashtags: Iterable[Any],
) -> FittedContent:
    """Trim generated content to the platform's limits and say what changed.

    Hashtags keep their order, so callers put required tags first. The caption
    budget leaves room for the hashtag line the publisher appends
    (``social.base.build_caption``). Placeholders are never cut in half: a
    caption that has to be trimmed is cut before a partial token.
    """
    spec = get_platform(provider)
    warnings: List[Dict[str, Any]] = []
    tags = clean_hashtags(hashtags)
    present = {tag.lower() for tag in tags}
    auto = [tag for tag in spec.auto_hashtags if tag.lower() not in present]

    if spec.hashtag_max is not None:
        room = max(spec.hashtag_max - len(auto), 0)
        if len(tags) > room:
            warnings.append(_warning("hashtags_trimmed", limit=spec.hashtag_max, dropped=tags[room:]))
            tags = tags[:room]

    fitted_title: Optional[str] = None
    if spec.title_max is not None:
        raw_title = (title or "").strip()
        cleaned_title = _strip_forbidden(raw_title, spec.forbidden_chars)
        if cleaned_title != raw_title:
            warnings.append(_warning("title_characters_removed", characters=spec.forbidden_chars))
        cleaned_title = " ".join(cleaned_title.split())
        if len(cleaned_title) > spec.title_max:
            warnings.append(_warning("title_trimmed", limit=spec.title_max))
            cleaned_title = _cut(cleaned_title, spec.title_max)
        if not cleaned_title:
            warnings.append(_warning("title_missing"))
        fitted_title = cleaned_title or None

    raw_caption = (caption or "").strip()
    fitted_caption = _strip_forbidden(raw_caption, spec.forbidden_chars)
    if fitted_caption != raw_caption:
        warnings.append(_warning("caption_characters_removed", characters=spec.forbidden_chars))
    tag_line = build_caption("", tags + auto, spec.caption_max)
    budget = spec.caption_max - (len(tag_line) + 2 if tag_line else 0)
    if len(fitted_caption) > budget:
        warnings.append(_warning("caption_trimmed", limit=spec.caption_max))
        fitted_caption = _cut(fitted_caption, max(budget, 0))

    return FittedContent(title=fitted_title, caption=fitted_caption, hashtags=tags, warnings=warnings)


def featured_hashtags(provider: str, hashtags: List[str]) -> List[str]:
    """The hashtags the platform shows prominently (YouTube: the first 3 above the title)."""
    count = get_platform(provider).featured_hashtags
    return list(hashtags[:count]) if count else []


def _cut(text: str, limit: int) -> str:
    """Cut at a word boundary without leaving half a placeholder."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    open_at = cut.rfind("{{")
    if open_at != -1 and "}}" not in cut[open_at:]:
        return cut[:open_at].rstrip()
    if not text[limit].isspace() and " " in cut:
        head = cut.rsplit(" ", 1)[0]
        if head.strip():
            cut = head
    return cut.rstrip()


__all__ = [
    "FittedContent",
    "GENERIC",
    "INSTAGRAM",
    "MentionResolution",
    "PLACEHOLDER_RE",
    "PlatformSpec",
    "YOUTUBE",
    "clean_hashtags",
    "featured_hashtags",
    "find_placeholders",
    "fit_content",
    "format_mention",
    "get_platform",
    "mention_placeholder",
    "normalize_handle",
    "resolve_mentions",
]
