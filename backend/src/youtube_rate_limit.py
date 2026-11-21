"""Coordinate cooldowns for direct YouTube downloads across video workers."""

import logging
import math
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from redis import Redis, RedisError

from .config import get_config

logger = logging.getLogger(__name__)
WAITING_MESSAGE = "YouTube is rate limiting downloads. SupoClip will retry automatically."
DEFAULT_RETRY_SECONDS = 60
COOLDOWN_KEY = "youtube:direct:cooldown"
_SIGN_IN_KEY = "youtube:direct:sign-in:{video_id}"
_EXTEND_COOLDOWN = """
local remaining = redis.call('PTTL', KEYS[1])
local delay = tonumber(ARGV[1])
if remaining >= delay then return remaining end
redis.call('SET', KEYS[1], '1', 'PX', delay)
return delay
"""


class YouTubeRateLimited(RuntimeError):
    """A 429 response or an active cooldown for the direct downloader."""

    def __init__(self, retry_seconds: int, *, upstream: bool):
        super().__init__(
            "YouTube is still rate limiting downloads. Retry this part later or upload the video file."
        )
        self.retry_seconds = retry_seconds
        self.upstream = upstream


class YouTubeSignInRequired(RuntimeError):
    def __init__(self):
        super().__init__("YouTube required sign-in to download this video. Upload the video file or retry later.")


def retry_seconds(header: str | None) -> int:
    if header:
        try:
            delay = int(header)
            if 0 <= delay <= 2**31 - 1:
                return max(DEFAULT_RETRY_SECONDS, delay)
        except ValueError:
            try:
                date = parsedate_to_datetime(header)
                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)
                return max(DEFAULT_RETRY_SECONDS, math.ceil((date - datetime.now(timezone.utc)).total_seconds()))
            except (TypeError, ValueError, OverflowError):
                pass
    return DEFAULT_RETRY_SECONDS


def _redis() -> Redis:
    config = get_config()
    return Redis(host=config.redis_host, port=config.redis_port, password=config.redis_password,
                 socket_connect_timeout=1, socket_timeout=1)


def check_cooldown(video_id: str) -> None:
    try:
        with _redis() as client:
            with client.pipeline(transaction=False) as pipe:
                sign_in, remaining_ms = pipe.exists(_SIGN_IN_KEY.format(video_id=video_id)).pttl(COOLDOWN_KEY).execute()
    except RedisError:
        logger.warning("Could not read the shared YouTube download cooldown")
        return
    if sign_in:
        raise YouTubeSignInRequired()
    if remaining_ms > 0:
        raise YouTubeRateLimited(math.ceil(remaining_ms / 1000), upstream=False)


def extend_cooldown(seconds: int) -> int:
    try:
        with _redis() as client:
            remaining_ms = client.eval(_EXTEND_COOLDOWN, 1, COOLDOWN_KEY, seconds * 1000)
        return math.ceil(remaining_ms / 1000)
    except RedisError:
        logger.warning("Could not save the shared YouTube download cooldown")
        return seconds


def remember_sign_in(video_id: str) -> None:
    try:
        with _redis() as client:
            client.set(_SIGN_IN_KEY.format(video_id=video_id), "1", ex=DEFAULT_RETRY_SECONDS)
    except RedisError:
        logger.warning("Could not share the YouTube sign-in challenge")
