"""
Campaign repository - database operations for reusable campaign rule sets
and their generated per-clip social content rows.

Campaigns hold the *template* (caption structure, hashtag rules, credits,
mention policy); the actual content lives in ``clip_social_content`` and is
written by the content generation stage.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_CAMPAIGN_COLUMNS = """
    id, user_id, name, description, is_default, rules, platform_overrides,
    platforms, created_at, updated_at
"""

_CLIP_CONTENT_COLUMNS = """
    id, user_id, task_id, clip_id, campaign_id, provider, title, caption,
    hashtags, mentions, unresolved, warnings, stale, generated_at,
    created_at, updated_at
"""


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


class CampaignRepository:
    """Repository for the campaigns and clip_social_content tables."""

    # ------------------------------------------------------------------
    # Campaigns
    # ------------------------------------------------------------------
    @staticmethod
    async def create_campaign(
        db: AsyncSession,
        *,
        user_id: str,
        name: str,
        description: Optional[str],
        is_default: bool,
        rules: Dict[str, Any],
        platform_overrides: Dict[str, Any],
        platforms: List[str],
    ) -> Dict[str, Any]:
        campaign_id = str(uuid4())
        await db.execute(
            text(
                """
                INSERT INTO campaigns (
                    id, user_id, name, description, is_default, rules,
                    platform_overrides, platforms, created_at, updated_at
                )
                VALUES (
                    :id, :user_id, :name, :description, :is_default,
                    CAST(:rules AS jsonb), CAST(:platform_overrides AS jsonb),
                    :platforms, NOW(), NOW()
                )
                """
            ),
            {
                "id": campaign_id,
                "user_id": user_id,
                "name": name,
                "description": description,
                "is_default": is_default,
                "rules": json.dumps(rules),
                "platform_overrides": json.dumps(platform_overrides),
                "platforms": list(platforms or []),
            },
        )
        await db.commit()
        campaign = await CampaignRepository.get_campaign(db, user_id, campaign_id)
        assert campaign is not None
        return campaign

    @staticmethod
    async def get_campaign(
        db: AsyncSession, user_id: str, campaign_id: str
    ) -> Optional[Dict[str, Any]]:
        result = await db.execute(
            text(
                f"""
                SELECT {_CAMPAIGN_COLUMNS}
                FROM campaigns
                WHERE id = :id AND user_id = :user_id
                """
            ),
            {"id": campaign_id, "user_id": user_id},
        )
        row = result.fetchone()
        return CampaignRepository.serialize_campaign(row) if row else None

    @staticmethod
    async def list_campaigns(db: AsyncSession, user_id: str) -> List[Dict[str, Any]]:
        result = await db.execute(
            text(
                f"""
                SELECT {_CAMPAIGN_COLUMNS}
                FROM campaigns
                WHERE user_id = :user_id
                ORDER BY is_default DESC, updated_at DESC
                """
            ),
            {"user_id": user_id},
        )
        return [CampaignRepository.serialize_campaign(row) for row in result.fetchall()]

    @staticmethod
    async def get_default_campaign(
        db: AsyncSession, user_id: str
    ) -> Optional[Dict[str, Any]]:
        result = await db.execute(
            text(
                f"""
                SELECT {_CAMPAIGN_COLUMNS}
                FROM campaigns
                WHERE user_id = :user_id AND is_default
                LIMIT 1
                """
            ),
            {"user_id": user_id},
        )
        row = result.fetchone()
        return CampaignRepository.serialize_campaign(row) if row else None

    @staticmethod
    async def update_campaign(
        db: AsyncSession, user_id: str, campaign_id: str, **fields: Any
    ) -> Optional[Dict[str, Any]]:
        allowed = {
            "name",
            "description",
            "is_default",
            "rules",
            "platform_overrides",
            "platforms",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"Cannot update campaign columns: {sorted(unknown)}")
        if not fields:
            return await CampaignRepository.get_campaign(db, user_id, campaign_id)
        assignments = []
        params: Dict[str, Any] = {"id": campaign_id, "user_id": user_id}
        for column, value in fields.items():
            if column in ("rules", "platform_overrides"):
                assignments.append(f"{column} = CAST(:{column} AS jsonb)")
                params[column] = json.dumps(value if value is not None else {})
            elif column == "platforms":
                assignments.append(f"{column} = :{column}")
                params[column] = list(value or [])
            else:
                assignments.append(f"{column} = :{column}")
                params[column] = value
        assignments.append("updated_at = NOW()")
        await db.execute(
            text(
                f"""
                UPDATE campaigns
                SET {', '.join(assignments)}
                WHERE id = :id AND user_id = :user_id
                """
            ),
            params,
        )
        await db.commit()
        return await CampaignRepository.get_campaign(db, user_id, campaign_id)

    @staticmethod
    async def clear_default(db: AsyncSession, user_id: str, *, keep_id: str) -> None:
        """Unset the default flag on every other campaign of the user."""
        await db.execute(
            text(
                """
                UPDATE campaigns
                SET is_default = FALSE, updated_at = NOW()
                WHERE user_id = :user_id AND is_default AND id <> :keep_id
                """
            ),
            {"user_id": user_id, "keep_id": keep_id},
        )
        await db.commit()

    @staticmethod
    async def delete_campaign(db: AsyncSession, user_id: str, campaign_id: str) -> bool:
        result = await db.execute(
            text(
                """
                DELETE FROM campaigns
                WHERE id = :id AND user_id = :user_id
                RETURNING id
                """
            ),
            {"id": campaign_id, "user_id": user_id},
        )
        row = result.fetchone()
        await db.commit()
        return row is not None

    # ------------------------------------------------------------------
    # Generated clip content (written by the content generation stage)
    # ------------------------------------------------------------------
    @staticmethod
    async def upsert_clip_content(
        db: AsyncSession,
        *,
        user_id: str,
        task_id: str,
        clip_id: str,
        campaign_id: Optional[str],
        provider: str,
        title: Optional[str],
        caption: Optional[str],
        hashtags: List[str],
        mentions: Dict[str, Any],
        unresolved: List[str],
        warnings: List[str],
    ) -> Dict[str, Any]:
        await db.execute(
            text(
                """
                INSERT INTO clip_social_content (
                    id, user_id, task_id, clip_id, campaign_id, provider, title,
                    caption, hashtags, mentions, unresolved, warnings, stale,
                    generated_at, created_at, updated_at
                )
                VALUES (
                    :id, :user_id, :task_id, :clip_id, :campaign_id, :provider,
                    :title, :caption, :hashtags, CAST(:mentions AS jsonb),
                    CAST(:unresolved AS jsonb), CAST(:warnings AS jsonb), FALSE,
                    NOW(), NOW(), NOW()
                )
                ON CONFLICT (clip_id, provider)
                DO UPDATE SET
                    user_id = EXCLUDED.user_id,
                    task_id = EXCLUDED.task_id,
                    campaign_id = EXCLUDED.campaign_id,
                    title = EXCLUDED.title,
                    caption = EXCLUDED.caption,
                    hashtags = EXCLUDED.hashtags,
                    mentions = EXCLUDED.mentions,
                    unresolved = EXCLUDED.unresolved,
                    warnings = EXCLUDED.warnings,
                    stale = FALSE,
                    generated_at = NOW(),
                    updated_at = NOW()
                """
            ),
            {
                "id": str(uuid4()),
                "user_id": user_id,
                "task_id": task_id,
                "clip_id": clip_id,
                "campaign_id": campaign_id,
                "provider": provider,
                "title": title,
                "caption": caption,
                "hashtags": list(hashtags or []),
                "mentions": json.dumps(mentions or {}),
                "unresolved": json.dumps(unresolved or []),
                "warnings": json.dumps(warnings or []),
            },
        )
        await db.commit()
        content = await CampaignRepository.get_clip_content(
            db, user_id, clip_id=clip_id, provider=provider
        )
        assert content is not None
        return content

    @staticmethod
    async def get_clip_content(
        db: AsyncSession,
        user_id: str,
        *,
        clip_id: str,
        provider: str,
    ) -> Optional[Dict[str, Any]]:
        result = await db.execute(
            text(
                f"""
                SELECT {_CLIP_CONTENT_COLUMNS}
                FROM clip_social_content
                WHERE clip_id = :clip_id AND provider = :provider AND user_id = :user_id
                """
            ),
            {"clip_id": clip_id, "provider": provider, "user_id": user_id},
        )
        row = result.fetchone()
        return CampaignRepository.serialize_clip_content(row) if row else None

    @staticmethod
    async def list_clip_content(
        db: AsyncSession,
        user_id: str,
        *,
        task_id: Optional[str] = None,
        clip_ids: Optional[List[str]] = None,
        provider: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = ["user_id = :user_id"]
        params: Dict[str, Any] = {"user_id": user_id}
        if task_id:
            clauses.append("task_id = :task_id")
            params["task_id"] = task_id
        if clip_ids:
            clauses.append("clip_id = ANY(:clip_ids)")
            params["clip_ids"] = list(clip_ids)
        if provider:
            clauses.append("provider = :provider")
            params["provider"] = provider
        result = await db.execute(
            text(
                f"""
                SELECT {_CLIP_CONTENT_COLUMNS}
                FROM clip_social_content
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT 1000
                """
            ),
            params,
        )
        return [
            CampaignRepository.serialize_clip_content(row) for row in result.fetchall()
        ]

    @staticmethod
    async def mark_campaign_contents_stale(
        db: AsyncSession, user_id: str, campaign_id: str
    ) -> int:
        """Flag generated content as stale after the campaign rules changed."""
        result = await db.execute(
            text(
                """
                UPDATE clip_social_content
                SET stale = TRUE, updated_at = NOW()
                WHERE campaign_id = :campaign_id AND user_id = :user_id AND NOT stale
                RETURNING id
                """
            ),
            {"campaign_id": campaign_id, "user_id": user_id},
        )
        count = len(result.fetchall())
        await db.commit()
        return count

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------
    @staticmethod
    def serialize_campaign(row: Any) -> Dict[str, Any]:
        return {
            "id": row.id,
            "user_id": row.user_id,
            "name": row.name,
            "description": row.description,
            "is_default": bool(row.is_default),
            "rules": _json_value(row.rules) or {},
            "platform_overrides": _json_value(row.platform_overrides) or {},
            "platforms": list(row.platforms or []),
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }

    @staticmethod
    def serialize_clip_content(row: Any) -> Dict[str, Any]:
        return {
            "id": row.id,
            "user_id": row.user_id,
            "task_id": row.task_id,
            "clip_id": row.clip_id,
            "campaign_id": row.campaign_id,
            "provider": row.provider,
            "title": row.title,
            "caption": row.caption,
            "hashtags": list(row.hashtags or []),
            "mentions": _json_value(row.mentions) or {},
            "unresolved": _json_value(row.unresolved) or [],
            "warnings": _json_value(row.warnings) or [],
            "stale": bool(row.stale),
            "generated_at": _iso(row.generated_at),
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }
