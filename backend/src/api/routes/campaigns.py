"""
Campaign routes.

Reusable caption/description/hashtag/mention rule sets (the *template* only;
content generation is a separate stage). Session headers and API keys both
work, so programmatic clients (MCP, scripts) can manage campaigns too.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ...auth_headers import resolve_authenticated_user_id
from ...config import get_config
from ...database import get_db
from ...services.campaign_service import CampaignError, CampaignService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/campaigns", tags=["campaigns"])


def _service(db: AsyncSession) -> CampaignService:
    return CampaignService(db)


async def _user_id(request: Request, db: AsyncSession) -> str:
    return await resolve_authenticated_user_id(request, db, get_config())


def _http_error(exc: CampaignError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


async def _json_body(request: Request) -> Dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001 - empty or invalid body
        return {}
    return payload if isinstance(payload, dict) else {}


@router.get("")
async def list_campaigns(request: Request, db: AsyncSession = Depends(get_db)):
    user_id = await _user_id(request, db)
    campaigns = await _service(db).list_campaigns(user_id)
    default = next((c for c in campaigns if c["is_default"]), None)
    return {"campaigns": campaigns, "total": len(campaigns), "default_id": default["id"] if default else None}


@router.post("")
async def create_campaign(request: Request, db: AsyncSession = Depends(get_db)):
    """Create a campaign rule set."""
    user_id = await _user_id(request, db)
    body = await _json_body(request)
    try:
        campaign = await _service(db).create_campaign(
            user_id,
            name=body.get("name") or "",
            description=body.get("description"),
            is_default=bool(body.get("is_default")),
            rules=body.get("rules"),
            platform_overrides=body.get("platform_overrides"),
            platforms=body.get("platforms"),
        )
    except CampaignError as exc:
        raise _http_error(exc)
    return {"campaign": campaign}


@router.get("/default")
async def get_default_campaign(request: Request, db: AsyncSession = Depends(get_db)):
    user_id = await _user_id(request, db)
    default = await _service(db).get_default_campaign(user_id)
    return {"campaign": default}


@router.post("/extract-rules")
async def extract_campaign_rules(request: Request, db: AsyncSession = Depends(get_db)):
    """Extract structured campaign rules from raw brief text using AI."""
    await _user_id(request, db)
    body = await _json_body(request)
    raw_text = body.get("text") or body.get("brief") or ""
    try:
        extracted = await _service(db).extract_rules_from_brief(raw_text)
    except CampaignError as exc:
        raise _http_error(exc)
    return {"extracted": extracted}


@router.get("/analytics")
async def get_campaigns_analytics(
    request: Request, db: AsyncSession = Depends(get_db)
):
    """Aggregate audience performance across all user campaigns."""
    user_id = await _user_id(request, db)
    return await _service(db).get_campaigns_analytics_overview(user_id)


@router.get("/{campaign_id}")
async def get_campaign(
    campaign_id: str, request: Request, db: AsyncSession = Depends(get_db)
):
    user_id = await _user_id(request, db)
    try:
        return {"campaign": await _service(db).get_campaign(user_id, campaign_id)}
    except CampaignError as exc:
        raise _http_error(exc)


@router.get("/{campaign_id}/analytics")
async def get_campaign_analytics(
    campaign_id: str, request: Request, db: AsyncSession = Depends(get_db)
):
    """Detailed audience performance analytics for a single campaign."""
    user_id = await _user_id(request, db)
    try:
        return await _service(db).get_campaign_analytics(user_id, campaign_id)
    except CampaignError as exc:
        raise _http_error(exc)


@router.patch("/{campaign_id}")
async def update_campaign(
    campaign_id: str, request: Request, db: AsyncSession = Depends(get_db)
):
    user_id = await _user_id(request, db)
    body = await _json_body(request)
    fields: Dict[str, Any] = {}
    for key in ("name", "description", "rules", "platform_overrides", "platforms"):
        if key in body:
            fields[key] = body[key]
    if "is_default" in body:
        fields["is_default"] = bool(body["is_default"])
    try:
        campaign = await _service(db).update_campaign(user_id, campaign_id, **fields)
    except CampaignError as exc:
        raise _http_error(exc)
    return {"campaign": campaign}


@router.post("/{campaign_id}/default")
async def set_default_campaign(
    campaign_id: str, request: Request, db: AsyncSession = Depends(get_db)
):
    """Make this campaign the user's default for new tasks."""
    user_id = await _user_id(request, db)
    try:
        campaign = await _service(db).set_default_campaign(user_id, campaign_id)
    except CampaignError as exc:
        raise _http_error(exc)
    return {"campaign": campaign}


@router.delete("/{campaign_id}")
async def delete_campaign(
    campaign_id: str, request: Request, db: AsyncSession = Depends(get_db)
):
    user_id = await _user_id(request, db)
    try:
        deleted = await _service(db).delete_campaign(user_id, campaign_id)
    except CampaignError as exc:
        raise _http_error(exc)
    if not deleted:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return {"message": "Campaign deleted"}
