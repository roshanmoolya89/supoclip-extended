"""
Campaign service - CRUD and validation for reusable caption/hashtag/mention
rule sets, and the campaign attachment on tasks.

Campaigns are the *template*: rules only. Actual per-clip, per-platform
content is generated later (see the social content stage) and stored in
``clip_social_content``.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..social.base import SUPPORTED_PROVIDERS
from ..repositories.campaign_repository import CampaignRepository

logger = logging.getLogger(__name__)

MAX_NAME_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 500
MAX_RULES_TEXT_LENGTH = 2000
MAX_HASHTAGS = 30
MAX_PLATFORMS = len(SUPPORTED_PROVIDERS)


# ---------------------------------------------------------------------------
# Extraction Schemas & Prompts
# ---------------------------------------------------------------------------
class ExtractedHashtagRules(BaseModel):
    required: List[str] = Field(
        default_factory=list,
        description="List of mandatory hashtags without '#' prefix (e.g. ['ad', 'MISFITZ'] or ['2BearsWeekly'])",
    )
    optional: List[str] = Field(
        default_factory=list,
        description="List of optional or recommended hashtags without '#' prefix",
    )
    max_count: Optional[int] = Field(
        default=None,
        description="Maximum number of hashtags allowed if stated (e.g. 2 or 3)",
    )


class ExtractedPlatformOverride(BaseModel):
    caption_structure: Optional[str] = None
    title_rules: Optional[str] = None
    hashtags: Optional[List[str]] = None
    credits_line: Optional[str] = None
    mention_policy: Optional[str] = None


class ExtractedCampaignRules(BaseModel):
    name: str = Field(
        description="A concise, recognizable name for this campaign (e.g. 'MISFITZ × Clipping Collective' or '2 Bears 1 Cave Ep. 347')"
    )
    description: str = Field(
        default="",
        description="Brief 1-2 sentence overview of what this campaign is for and its main goal",
    )
    platforms: List[str] = Field(
        default_factory=lambda: ["youtube", "tiktok", "instagram"],
        description="Allowed/target platforms mentioned in the brief among 'youtube', 'tiktok', 'instagram'",
    )
    caption_structure: str = Field(
        default="",
        description="Key copywriting blueprint for the caption (e.g. hook line, talking point, CTA, mention placement)",
    )
    title_rules: str = Field(
        default="",
        description="Title rules for platforms that use titles (like YouTube Shorts), e.g. character length, style, format",
    )
    credits_line: str = Field(
        default="",
        description="How creator or sponsor should be credited, using {{mention.platform}} or handles if specified",
    )
    mention_policy: str = Field(
        default="",
        description="Rules regarding mentions, tags, and creator handles (e.g. tag Antihero Studios and creator handle on screen)",
    )
    tone: str = Field(
        default="",
        description="The voice, mood, and tone (e.g. 'high-energy gaming hype', 'organic comedy meme page', 'positive streamer community')",
    )
    topics_to_avoid: str = Field(
        default="",
        description="Topics, words, or footage strictly forbidden by the brief (DO NOT CLIP, slurs, politics, brand disses, hate farming)",
    )
    hashtag_rules: ExtractedHashtagRules = Field(
        default_factory=ExtractedHashtagRules,
        description="Hashtags specified by the brief",
    )
    platform_overrides: Dict[str, ExtractedPlatformOverride] = Field(
        default_factory=dict,
        description="Platform-specific handle tags or caption overrides (keyed by 'youtube', 'tiktok', 'instagram')",
    )


CAMPAIGN_EXTRACT_SYSTEM_PROMPT = """You are an expert social media campaign strategist and copywriter.
Analyze the provided clipping campaign brief or posting instructions (which may come from Discord, Whop, an agency doc, or an email).

Your task:
Extract the exact copywriting and publishing rules into a structured campaign configuration.

Extraction Guidelines:
1. Ignore operational noise: Do NOT include payout amounts, view bounty formulas, Whop verification steps, screen-recording rules, or bot-screening procedures in the rules or caption structures.
2. Target platforms: Extract which platforms are allowed (match to 'youtube', 'tiktok', 'instagram').
3. Caption structure: Synthesize the specific copy requirements (e.g., "Mention Lacy by name, 1-2 sentences, include CTA to check bio").
4. Hashtags: Separate mandatory hashtags (without '#' prefix) from optional hashtags.
5. Credits & Mentions: Identify how creators, sponsors, or studios must be credited. Where handles vary by platform (e.g., TikTok vs Instagram vs YouTube), place the specific tags into platform_overrides.
6. Guardrails / Topics to avoid: Extract all "DO NOT POST" or "DO NOT CLIP" restrictions (e.g., no brand disses, no politics, no hate farming, no sponsor reads).
7. Tone: Identify the intended style or voice (e.g., organic comedy, gaming commentary, hype)."""


class CampaignError(Exception):
    """Base class for user-facing campaign errors."""

    status_code = 400


class CampaignNotFound(CampaignError):
    status_code = 404


def _clean_hashtag_list(value: Any, *, field: str) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(tag, str) for tag in value):
        raise CampaignError(f"{field} must be a list of strings")
    cleaned: List[str] = []
    seen: set = set()
    for tag in value:
        normalized = tag.strip().lstrip("#").strip()
        if not normalized:
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(normalized)
        if len(cleaned) >= MAX_HASHTAGS:
            break
    return cleaned


def _validate_rules(rules: Any) -> Dict[str, Any]:
    """Validate the documented ``rules`` keys; unknown keys are kept as-is."""
    if rules is None:
        return {}
    if not isinstance(rules, dict):
        raise CampaignError("rules must be an object")
    hashtag_rules = rules.get("hashtag_rules")
    if hashtag_rules is not None:
        if not isinstance(hashtag_rules, dict):
            raise CampaignError("rules.hashtag_rules must be an object")
        cleaned = dict(hashtag_rules)
        cleaned["required"] = _clean_hashtag_list(
            hashtag_rules.get("required"), field="rules.hashtag_rules.required"
        )
        cleaned["optional"] = _clean_hashtag_list(
            hashtag_rules.get("optional"), field="rules.hashtag_rules.optional"
        )
        max_count = hashtag_rules.get("max_count")
        if max_count is not None and (
            not isinstance(max_count, int) or not 0 < max_count <= MAX_HASHTAGS
        ):
            raise CampaignError(f"rules.hashtag_rules.max_count must be 1..{MAX_HASHTAGS}")
        rules = {**rules, "hashtag_rules": cleaned}
    for key in ("caption_structure", "title_rules", "credits_line", "mention_policy", "tone", "topics_to_avoid"):
        value = rules.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > MAX_RULES_TEXT_LENGTH):
            raise CampaignError(
                f"rules.{key} must be text of at most {MAX_RULES_TEXT_LENGTH} characters"
            )
    return rules


def _validate_platform_overrides(overrides: Any) -> Dict[str, Any]:
    if overrides is None:
        return {}
    if not isinstance(overrides, dict):
        raise CampaignError("platform_overrides must be an object keyed by platform")
    cleaned: Dict[str, Any] = {}
    for provider, override in overrides.items():
        if provider not in SUPPORTED_PROVIDERS:
            raise CampaignError(
                f"Unknown platform '{provider}'. Supported: {', '.join(SUPPORTED_PROVIDERS)}"
            )
        if override is None:
            continue
        if not isinstance(override, dict):
            raise CampaignError(f"platform_overrides.{provider} must be an object")
        cleaned[provider] = {
            key: value
            for key, value in override.items()
            if key in ("caption_structure", "title_rules", "hashtags", "credits_line", "mention_policy")
        }
        hashtags = cleaned[provider].get("hashtags")
        if hashtags is not None:
            cleaned[provider]["hashtags"] = _clean_hashtag_list(
                hashtags, field=f"platform_overrides.{provider}.hashtags"
            )
    return cleaned


def _validate_platforms(platforms: Any) -> List[str]:
    if platforms is None:
        return []
    if not isinstance(platforms, list) or not all(isinstance(p, str) for p in platforms):
        raise CampaignError("platforms must be a list of platform names")
    seen: set = set()
    cleaned: List[str] = []
    for platform in platforms:
        if platform not in SUPPORTED_PROVIDERS:
            raise CampaignError(
                f"Unknown platform '{platform}'. Supported: {', '.join(SUPPORTED_PROVIDERS)}"
            )
        if platform not in seen:
            seen.add(platform)
            cleaned.append(platform)
        if len(cleaned) >= MAX_PLATFORMS:
            break
    return cleaned


class CampaignService:
    """User-facing campaign management."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_campaigns(self, user_id: str) -> List[Dict[str, Any]]:
        return await CampaignRepository.list_campaigns(self.db, user_id)

    async def get_campaign(self, user_id: str, campaign_id: str) -> Dict[str, Any]:
        campaign = await CampaignRepository.get_campaign(self.db, user_id, campaign_id)
        if not campaign:
            raise CampaignNotFound("Campaign not found")
        return campaign

    async def get_default_campaign(self, user_id: str) -> Optional[Dict[str, Any]]:
        return await CampaignRepository.get_default_campaign(self.db, user_id)

    async def create_campaign(
        self,
        user_id: str,
        *,
        name: str,
        description: Optional[str] = None,
        is_default: bool = False,
        rules: Optional[Dict[str, Any]] = None,
        platform_overrides: Optional[Dict[str, Any]] = None,
        platforms: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            raise CampaignError(
                f"A campaign name of 1..{MAX_NAME_LENGTH} characters is required"
            )
        description = (description or "").strip() or None
        if description and len(description) > MAX_DESCRIPTION_LENGTH:
            raise CampaignError(
                f"Description must be at most {MAX_DESCRIPTION_LENGTH} characters"
            )
        if is_default:
            # The unique partial index allows only one default per user, so
            # demote the others before this insert.
            await CampaignRepository.clear_default(self.db, user_id, keep_id="")
        campaign = await CampaignRepository.create_campaign(
            self.db,
            user_id=user_id,
            name=name,
            description=description,
            is_default=bool(is_default),
            rules=_validate_rules(rules),
            platform_overrides=_validate_platform_overrides(platform_overrides),
            platforms=_validate_platforms(platforms),
        )
        return campaign

    async def update_campaign(
        self, user_id: str, campaign_id: str, **fields: Any
    ) -> Dict[str, Any]:
        await self.get_campaign(user_id, campaign_id)
        if "name" in fields:
            name = (fields["name"] or "").strip()
            if not name or len(name) > MAX_NAME_LENGTH:
                raise CampaignError(
                    f"A campaign name of 1..{MAX_NAME_LENGTH} characters is required"
                )
            fields["name"] = name
        if "description" in fields:
            description = (fields["description"] or "").strip() or None
            if description and len(description) > MAX_DESCRIPTION_LENGTH:
                raise CampaignError(
                    f"Description must be at most {MAX_DESCRIPTION_LENGTH} characters"
                )
            fields["description"] = description
        if "rules" in fields:
            fields["rules"] = _validate_rules(fields["rules"])
        if "platform_overrides" in fields:
            fields["platform_overrides"] = _validate_platform_overrides(
                fields["platform_overrides"]
            )
        if "platforms" in fields:
            fields["platforms"] = _validate_platforms(fields["platforms"])
        if fields.get("is_default"):
            # The unique partial index allows only one default per user, so
            # demote the others before this update.
            await CampaignRepository.clear_default(self.db, user_id, keep_id=campaign_id)
        campaign = await CampaignRepository.update_campaign(
            self.db, user_id, campaign_id, **fields
        )
        if not campaign:
            raise CampaignNotFound("Campaign not found")
        # Rule changes make previously generated content stale; the UI offers
        # regeneration per clip or in bulk (review screen).
        rules_changed = any(
            key in fields for key in ("rules", "platform_overrides", "platforms")
        )
        if rules_changed:
            await CampaignRepository.mark_campaign_contents_stale(
                self.db, user_id, campaign_id
            )
        return campaign

    async def set_default_campaign(self, user_id: str, campaign_id: str) -> Dict[str, Any]:
        campaign = await self.get_campaign(user_id, campaign_id)
        await CampaignRepository.clear_default(self.db, user_id, keep_id=campaign_id)
        updated = await CampaignRepository.update_campaign(
            self.db, user_id, campaign_id, is_default=True
        )
        assert updated is not None
        return updated

    async def delete_campaign(self, user_id: str, campaign_id: str) -> bool:
        # Ownership check first so a foreign id cannot probe deletion.
        await self.get_campaign(user_id, campaign_id)
        return await CampaignRepository.delete_campaign(self.db, user_id, campaign_id)

    async def extract_rules_from_brief(
        self,
        raw_brief: str,
        extractor: Optional[Callable[[str], Any]] = None,
    ) -> Dict[str, Any]:
        """Parse raw campaign instructions into structured rules using AI."""
        text = (raw_brief or "").strip()
        if not text:
            raise CampaignError("Brief text cannot be empty")
        if len(text) > 50000:
            raise CampaignError("Brief text is too long (maximum 50,000 characters)")

        if extractor is not None:
            data = await extractor(text)
        else:
            from ..workflows import llm

            agent = llm.build_agent(
                ExtractedCampaignRules, CAMPAIGN_EXTRACT_SYSTEM_PROMPT, structural=False
            )
            result = await llm.run(agent, f"Campaign Brief:\n\n{text}", timeout=60)
            data = result.output

        # Clean platforms
        raw_platforms = getattr(data, "platforms", None) or []
        valid_platforms = [p for p in raw_platforms if p in SUPPORTED_PROVIDERS]
        if not valid_platforms:
            valid_platforms = list(SUPPORTED_PROVIDERS)

        # Clean platform overrides
        overrides_dict: Dict[str, Any] = {}
        raw_overrides = getattr(data, "platform_overrides", None) or {}
        if isinstance(raw_overrides, dict):
            for p, o in raw_overrides.items():
                if p in SUPPORTED_PROVIDERS:
                    if hasattr(o, "model_dump"):
                        overrides_dict[p] = o.model_dump(exclude_none=True)
                    elif isinstance(o, dict):
                        overrides_dict[p] = o

        hr = getattr(data, "hashtag_rules", None)
        req_tags = getattr(hr, "required", None) if hr else []
        opt_tags = getattr(hr, "optional", None) if hr else []
        max_c = getattr(hr, "max_count", None) if hr else None

        name_val = getattr(data, "name", "") or "Untitled Campaign"
        desc_val = getattr(data, "description", "") or ""
        struct_val = getattr(data, "caption_structure", "") or ""
        title_val = getattr(data, "title_rules", "") or ""
        credits_val = getattr(data, "credits_line", "") or ""
        mention_val = getattr(data, "mention_policy", "") or ""
        tone_val = getattr(data, "tone", "") or ""
        avoid_val = getattr(data, "topics_to_avoid", "") or ""

        return {
            "name": str(name_val)[:MAX_NAME_LENGTH],
            "description": str(desc_val)[:MAX_DESCRIPTION_LENGTH],
            "platforms": valid_platforms,
            "rules": {
                "caption_structure": str(struct_val)[:MAX_RULES_TEXT_LENGTH],
                "title_rules": str(title_val)[:MAX_RULES_TEXT_LENGTH],
                "credits_line": str(credits_val)[:MAX_RULES_TEXT_LENGTH],
                "mention_policy": str(mention_val)[:MAX_RULES_TEXT_LENGTH],
                "tone": str(tone_val)[:MAX_RULES_TEXT_LENGTH],
                "topics_to_avoid": str(avoid_val)[:MAX_RULES_TEXT_LENGTH],
                "hashtag_rules": {
                    "required": [str(t).lstrip("#").strip() for t in (req_tags or []) if str(t).strip()],
                    "optional": [str(t).lstrip("#").strip() for t in (opt_tags or []) if str(t).strip()],
                    "max_count": max_c if isinstance(max_c, int) and 0 < max_c <= MAX_HASHTAGS else None,
                },
            },
            "platform_overrides": overrides_dict,
        }
