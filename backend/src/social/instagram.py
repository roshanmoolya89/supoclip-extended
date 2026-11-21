"""
Instagram Reels publishing via the Instagram API with Instagram Login.

This is Meta's newer "business login" flow: it needs an Instagram
professional (Business or Creator) account but *not* a linked Facebook Page.

OAuth: ``instagram.com/oauth/authorize`` -> short-lived token ->
long-lived token (60 days, refreshable once it is older than 24 hours).
Upload: Instagram does not accept file uploads. It fetches the video from a
public URL, so the caller must supply ``PublishRequest.public_media_url``.
Metrics: ``/{media_id}?fields=like_count,comments_count`` plus
``/{media_id}/insights``.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlencode, urlparse

from ..config import Config, get_config
from ..media.ffmpeg import ffprobe_duration, ffprobe_video_size
from .base import (
    DEFAULT_HTTP_TIMEOUT,
    AccountProfile,
    OAuthTokens,
    PostMetrics,
    PublishRequest,
    PublishResult,
    SocialProvider,
    SocialProviderError,
    ambiguous_outcome,
    build_caption,
)

logger = logging.getLogger(__name__)

API_VERSION = "v21.0"
AUTHORIZE_URL = "https://www.instagram.com/oauth/authorize"
SHORT_TOKEN_URL = "https://api.instagram.com/oauth/access_token"
GRAPH_BASE = "https://graph.instagram.com"
GRAPH_API = f"{GRAPH_BASE}/{API_VERSION}"

# Meta / Unified Login constants
FB_DIALOG_OAUTH_URL = f"https://www.facebook.com/{API_VERSION}/dialog/oauth"
FB_GRAPH_BASE = "https://graph.facebook.com"
FB_GRAPH_API = f"{FB_GRAPH_BASE}/{API_VERSION}"
FB_TOKEN_URL = f"{FB_GRAPH_API}/oauth/access_token"

SCOPES = (
    "instagram_business_basic",
    "instagram_business_content_publishing",
    "instagram_business_manage_insights",
)

CAPTION_MAX_LENGTH = 2200
CONTAINER_POLL_INTERVAL_SECONDS = 5
CONTAINER_POLL_TIMEOUT_SECONDS = 600

INSIGHT_METRIC_SETS = (
    "views,reach,shares,saved",
    "plays,reach,shares,saved",
)


def validate_instagram_video(file_path: str) -> None:
    """Validate video specifications for Instagram Reels before initiating container creation.

    Confirmed Meta specifications for Instagram Reels via Graph API:
    - File exists and is non-empty.
    - Max file size: 1 GB (1,073,741,824 bytes).
    - Duration: between 3.0 seconds and 900.0 seconds (15 minutes).
    - Dimensions: width >= 500 px.
    - Aspect ratio: between 0.01:1 and 10:1 (9:16 recommended).
    - Video stream: must contain a valid video stream.
    - Audio: optional (audio-less clips allowed).
    """
    path = Path(file_path)
    if not path.is_file():
        raise SocialProviderError(f"Video file not found: {file_path}")

    file_size = path.stat().st_size
    if file_size == 0:
        raise SocialProviderError("Video file is empty.")
    if file_size > 1024 * 1024 * 1024:
        raise SocialProviderError(
            f"Video file size ({file_size / (1024 * 1024):.1f} MB) exceeds Instagram's 1 GB limit."
        )

    try:
        duration = ffprobe_duration(path)
    except Exception as exc:
        raise SocialProviderError(f"Could not inspect video duration for Instagram: {exc}") from exc

    if duration < 3.0:
        raise SocialProviderError(
            f"Instagram Reels must be at least 3 seconds long (got {duration:.1f}s)."
        )
    if duration > 900.0:
        raise SocialProviderError(
            f"Instagram Reels must not exceed 15 minutes (got {duration:.1f}s)."
        )

    try:
        width, height = ffprobe_video_size(path)
    except Exception as exc:
        raise SocialProviderError(f"Could not inspect video dimensions for Instagram: {exc}") from exc

    if width < 500:
        raise SocialProviderError(
            f"Instagram Reels require a minimum width of 500px (got {width}px)."
        )
    if height <= 0:
        raise SocialProviderError(f"Invalid video height: {height}px.")

    ratio = width / height
    if ratio < 0.01 or ratio > 10.0:
        raise SocialProviderError(
            f"Instagram Reels aspect ratio must be between 0.01:1 and 10:1 (got {ratio:.2f})."
        )


class InstagramProvider(SocialProvider):
    name = "instagram"
    display_name = "Instagram Reels"
    supported_privacy_levels = ("public",)
    needs_local_file = True

    def __init__(self, config: Optional[Config] = None, session=None, sleep=time.sleep):
        super().__init__(session)
        self.config = config or get_config()
        self._sleep = sleep

    @property
    def is_configured(self) -> bool:
        return bool(self.config.instagram_app_id and self.config.instagram_app_secret)

    @property
    def is_unified_login(self) -> bool:
        return bool(
            getattr(self.config, "instagram_config_id", None)
            or getattr(self.config, "instagram_oauth_uri", None)
        )

    @property
    def graph_api_base(self) -> str:
        return FB_GRAPH_API if self.is_unified_login else GRAPH_API

    # -- OAuth ----------------------------------------------------------
    def build_authorize_url(
        self, *, state: str, redirect_uri: str, code_challenge: Optional[str] = None
    ) -> str:
        if self.is_unified_login:
            if getattr(self.config, "instagram_oauth_uri", None):
                parsed = urlparse(self.config.instagram_oauth_uri)
                params = parse_qs(parsed.query)
                flat_params = {k: v[-1] for k, v in params.items()}
                flat_params["client_id"] = self.config.instagram_app_id or flat_params.get("client_id", "")
                if getattr(self.config, "instagram_config_id", None):
                    flat_params["config_id"] = self.config.instagram_config_id
                flat_params["redirect_uri"] = redirect_uri
                flat_params["state"] = state
                flat_params["response_type"] = "code"
                base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                return f"{base}?{urlencode(flat_params)}"

            params = {
                "client_id": self.config.instagram_app_id,
                "config_id": self.config.instagram_config_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "state": state,
            }
            return f"{FB_DIALOG_OAUTH_URL}?{urlencode(params)}"

        params = {
            "client_id": self.config.instagram_app_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": ",".join(SCOPES),
            "state": state,
        }
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: Optional[str] = None
    ) -> OAuthTokens:
        # Instagram/Facebook appends "#_" to the code in some redirects.
        code = code.split("#")[0]
        if self.is_unified_login:
            response = self.http.get(
                FB_TOKEN_URL,
                params={
                    "client_id": self.config.instagram_app_id,
                    "client_secret": self.config.instagram_app_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
                timeout=DEFAULT_HTTP_TIMEOUT,
            )
            if response.status_code >= 400:
                raise SocialProviderError(
                    f"Meta token exchange failed: {self._extract_error(response)}"
                )
            payload = response.json()
            short_token = payload.get("access_token")
            if not short_token:
                raise SocialProviderError("Meta did not return an access token")

            long_response = self.http.get(
                FB_TOKEN_URL,
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": self.config.instagram_app_id,
                    "client_secret": self.config.instagram_app_secret,
                    "fb_exchange_token": short_token,
                },
                timeout=DEFAULT_HTTP_TIMEOUT,
            )
            if long_response.status_code < 400:
                tokens = self._parse_long_lived(long_response.json())
            else:
                tokens = self._parse_long_lived(payload)
            tokens.raw["unified_login"] = True
            return tokens

        response = self.http.post(
            SHORT_TOKEN_URL,
            data={
                "client_id": self.config.instagram_app_id,
                "client_secret": self.config.instagram_app_secret,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code": code,
            },
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        if response.status_code >= 400:
            raise SocialProviderError(
                f"Instagram token exchange failed: {self._extract_error(response)}"
            )
        short_payload = response.json()
        short_token = short_payload.get("access_token")
        if not short_token:
            raise SocialProviderError("Instagram did not return an access token")

        long_response = self.http.get(
            f"{GRAPH_BASE}/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": self.config.instagram_app_secret,
                "access_token": short_token,
            },
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        if long_response.status_code >= 400:
            raise SocialProviderError(
                "Instagram long-lived token exchange failed: "
                f"{self._extract_error(long_response)}"
            )
        long_payload = long_response.json()
        tokens = self._parse_long_lived(long_payload)
        tokens.raw["user_id"] = short_payload.get("user_id")
        tokens.scopes = ",".join(SCOPES)
        return tokens

    def refresh_tokens(self, refresh_token: str) -> OAuthTokens:
        if self.is_unified_login:
            response = self.http.get(
                FB_TOKEN_URL,
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": self.config.instagram_app_id,
                    "client_secret": self.config.instagram_app_secret,
                    "fb_exchange_token": refresh_token,
                },
                timeout=DEFAULT_HTTP_TIMEOUT,
            )
            if response.status_code >= 400:
                raise SocialProviderError(
                    f"Meta token refresh failed: {self._extract_error(response)}",
                    reauth=True,
                )
            tokens = self._parse_long_lived(response.json())
            tokens.raw["unified_login"] = True
            return tokens

        # Long-lived Instagram tokens refresh themselves; the "refresh token"
        # we store is simply the current long-lived token.
        response = self.http.get(
            f"{GRAPH_BASE}/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": refresh_token},
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        if response.status_code >= 400:
            raise SocialProviderError(
                f"Instagram token refresh failed: {self._extract_error(response)}",
                reauth=True,
            )
        return self._parse_long_lived(response.json())

    @staticmethod
    def _parse_long_lived(payload: Dict[str, Any]) -> OAuthTokens:
        token = payload.get("access_token")
        if not token:
            raise SocialProviderError("Instagram did not return a long-lived token")
        expires_in = payload.get("expires_in")
        expires_at = None
        if expires_in:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
        return OAuthTokens(
            access_token=token,
            refresh_token=token,
            expires_at=expires_at,
            raw={"token_type": payload.get("token_type")},
        )

    # Instagram Login has no token revocation endpoint (users remove the app
    # from their Instagram settings), so ``revoke_tokens`` keeps the base
    # no-op; disconnecting still deletes the stored token.

    def fetch_profile(self, access_token: str) -> AccountProfile:
        if self.is_unified_login:
            ig_account = None
            try:
                assigned_resp = self.http.get(
                    f"{FB_GRAPH_API}/me/assigned_instagram_accounts",
                    params={"fields": "id,username,name,profile_picture_url"},
                    headers=self._auth_headers(access_token),
                    timeout=DEFAULT_HTTP_TIMEOUT,
                )
                if assigned_resp.status_code == 200:
                    data = assigned_resp.json().get("data") or []
                    ig_account = next((account for account in data if account.get("id")), None)
            except Exception:
                pass

            if not ig_account:
                try:
                    pages_resp = self.http.get(
                        f"{FB_GRAPH_API}/me/accounts",
                        params={"fields": "id,name,instagram_business_account{id,username,name,profile_picture_url}"},
                        headers=self._auth_headers(access_token),
                        timeout=DEFAULT_HTTP_TIMEOUT,
                    )
                    if pages_resp.status_code == 200:
                        for page in pages_resp.json().get("data") or []:
                            iba = page.get("instagram_business_account")
                            if iba and iba.get("id"):
                                ig_account = iba
                                break
                except Exception:
                    pass

            if not ig_account:
                raise SocialProviderError(
                    "No Instagram professional (Business or Creator) account found for this login. "
                    "Ensure your Instagram account is a Business or Creator account and added to your "
                    "Meta Business portfolio or Facebook Page."
                )

            ig_id = str(ig_account["id"])
            username = ig_account.get("username")
            display_name = ig_account.get("name") or username or f"Instagram ({ig_id})"
            avatar_url = ig_account.get("profile_picture_url")

            return AccountProfile(
                external_account_id=ig_id,
                display_name=display_name,
                username=username,
                avatar_url=avatar_url,
                metadata={
                    "ig_user_id": ig_id,
                    "unified_login": True,
                    "app_scoped_id": ig_id,
                },
            )

        response = self.http.get(
            f"{GRAPH_API}/me",
            params={"fields": "id,user_id,username,name,profile_picture_url,account_type"},
            headers=self._auth_headers(access_token),
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        self._raise_for_status(response, "load the Instagram profile")
        payload = response.json()
        ig_id = str(payload.get("user_id") or payload.get("id") or "")
        if not ig_id:
            raise SocialProviderError("Instagram did not return an account id")
        account_type = payload.get("account_type")
        if account_type and account_type.upper() not in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"}:
            raise SocialProviderError(
                "Instagram publishing requires a professional (Business or Creator) "
                f"account; this account is '{account_type}'."
            )
        return AccountProfile(
            external_account_id=ig_id,
            display_name=payload.get("name") or payload.get("username"),
            username=payload.get("username"),
            avatar_url=payload.get("profile_picture_url"),
            metadata={
                "ig_user_id": ig_id,
                "app_scoped_id": payload.get("id"),
                "account_type": account_type,
            },
        )

    # -- publishing -----------------------------------------------------
    def publish(self, access_token: str, request: PublishRequest) -> PublishResult:
        if not request.public_media_url:
            raise SocialProviderError(
                "Instagram needs a publicly reachable video URL. Set NEXT_PUBLIC_APP_URL "
                "(or SOCIAL_PUBLIC_MEDIA_BASE_URL) to a URL Instagram can fetch."
            )
        if request.file_path and os.path.isfile(request.file_path):
            validate_instagram_video(request.file_path)
        caption = build_caption(request.caption or request.title, request.hashtags, CAPTION_MAX_LENGTH)

        target = "me"
        if self.is_unified_login:
            target = request.account_metadata.get("ig_user_id") or "me"

        create_response = self.http.post(
            f"{self.graph_api_base}/{target}/media",
            data={
                "media_type": "REELS",
                "video_url": request.public_media_url,
                "caption": caption,
                "share_to_feed": "true",
            },
            headers=self._auth_headers(access_token),
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        self._raise_for_status(create_response, "create the Instagram media container")
        container_id = create_response.json().get("id")
        if not container_id:
            raise SocialProviderError("Instagram did not return a media container id")

        return PublishResult(
            external_post_id=None,
            external_url=None,
            pending_handle=str(container_id),
            raw={"container_id": str(container_id), "ig_user_id": target},
        )

    def check_container_status(self, access_token: str, container_id: str) -> Dict[str, Any]:
        response = self.http.get(
            f"{self.graph_api_base}/{container_id}",
            params={"fields": "status_code,status"},
            headers=self._auth_headers(access_token),
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        self._raise_for_status(response, "check the Instagram media container")
        payload = response.json()
        status_code = payload.get("status_code")
        if status_code in {"ERROR", "EXPIRED"}:
            raise SocialProviderError(
                f"Instagram could not process the video: {payload.get('status') or status_code}",
                rejected=True,
            )
        return payload

    def complete_publish(
        self, access_token: str, container_id: str, ig_user_id: Optional[str] = None
    ) -> PublishResult:
        with ambiguous_outcome("publish the Instagram reel"):
            target = "me"
            if self.is_unified_login:
                target = ig_user_id or "me"
                if target == "me":
                    try:
                        owner_resp = self.http.get(
                            f"{self.graph_api_base}/{container_id}",
                            params={"fields": "owner"},
                            headers=self._auth_headers(access_token),
                            timeout=DEFAULT_HTTP_TIMEOUT,
                        )
                        if owner_resp.status_code == 200:
                            owner_id = owner_resp.json().get("owner", {}).get("id")
                            if owner_id:
                                target = owner_id
                    except Exception:
                        pass

            publish_response = self.http.post(
                f"{self.graph_api_base}/{target}/media_publish",
                data={"creation_id": container_id},
                headers=self._auth_headers(access_token),
                timeout=DEFAULT_HTTP_TIMEOUT,
            )
            self._raise_for_status(publish_response, "publish the Instagram reel")
            media_id = publish_response.json().get("id")
        if not media_id:
            raise SocialProviderError("Instagram publish finished without a media id")

        permalink = None
        try:
            link_response = self.http.get(
                f"{self.graph_api_base}/{media_id}",
                params={"fields": "permalink"},
                headers=self._auth_headers(access_token),
                timeout=DEFAULT_HTTP_TIMEOUT,
            )
            if link_response.status_code < 400:
                permalink = link_response.json().get("permalink")
        except Exception:  # pragma: no cover - best effort
            logger.debug("Could not load Instagram permalink", exc_info=True)

        return PublishResult(
            external_post_id=str(media_id),
            external_url=permalink,
            raw={"container_id": container_id, "media_id": str(media_id)},
        )

    def resolve_pending(
        self, access_token: str, pending_handle: str
    ) -> Optional[PublishResult]:
        payload = self.check_container_status(access_token, pending_handle)
        status_code = payload.get("status_code")
        if status_code == "FINISHED":
            return self.complete_publish(access_token, pending_handle)
        if status_code == "PUBLISHED":
            return PublishResult(
                external_post_id=str(pending_handle),
                external_url=None,
                raw=payload,
            )
        return None

    # -- analytics ------------------------------------------------------
    def fetch_metrics(
        self, access_token: str, external_post_id: str, account_metadata: Dict[str, Any]
    ) -> PostMetrics:
        response = self.http.get(
            f"{self.graph_api_base}/{external_post_id}",
            params={"fields": "like_count,comments_count,permalink"},
            headers=self._auth_headers(access_token),
            timeout=DEFAULT_HTTP_TIMEOUT,
        )
        self._raise_for_status(response, "load Instagram media statistics")
        basic = response.json()
        metrics = PostMetrics(
            likes=_to_int(basic.get("like_count")),
            comments=_to_int(basic.get("comments_count")),
            raw={"basic": basic},
        )

        for metric_set in INSIGHT_METRIC_SETS:
            insight_response = self.http.get(
                f"{self.graph_api_base}/{external_post_id}/insights",
                params={"metric": metric_set},
                headers=self._auth_headers(access_token),
                timeout=DEFAULT_HTTP_TIMEOUT,
            )
            if insight_response.status_code >= 400:
                continue
            values: Dict[str, Optional[int]] = {}
            for entry in insight_response.json().get("data") or []:
                name = entry.get("name")
                entry_values = entry.get("values") or []
                value = entry_values[0].get("value") if entry_values else entry.get("value")
                values[name] = _to_int(value)
            metrics.views = values.get("views", values.get("plays"))
            metrics.shares = values.get("shares")
            metrics.saves = values.get("saved")
            metrics.raw["insights"] = values
            break
        return metrics

    # -- helpers --------------------------------------------------------
    @staticmethod
    def _auth_headers(access_token: str) -> Dict[str, str]:
        # Graph API calls take the token as a header so it never lands in a
        # URL (and from there in exception messages or proxy logs). The token
        # exchange and refresh endpoints only accept query parameters.
        return {"Authorization": f"Bearer {access_token}"}

    def _raise_for_status(self, response, action: str) -> None:
        if response.status_code < 400:
            return
        message = self._extract_error(response)
        lowered = message.lower()
        if response.status_code in (401,) or "oauth" in lowered or "session has expired" in lowered or "(190)" in message:
            raise SocialProviderError(
                f"Instagram rejected the credentials while trying to {action}: {message}",
                reauth=True,
            )
        if "(80002)" in message or "(4)" in message or "(17)" in message or "(32)" in message or "rate limit" in lowered:
            raise SocialProviderError(
                f"Instagram rate limit reached while trying to {action}: {message}",
                retryable=True,
            )
        retryable = response.status_code >= 500
        raise SocialProviderError(f"Failed to {action}: {message}", retryable=retryable)


def _to_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
