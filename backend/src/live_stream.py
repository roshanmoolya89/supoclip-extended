"""Resolve a live HLS rendition and record a finite, zero-based source file."""

import asyncio
from base64 import b64encode
from collections import deque
from contextlib import suppress
from dataclasses import dataclass
from functools import cache
import ipaddress
import json
import math
import os
import re
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from .config import get_config
from .media.ffmpeg import ffprobe_duration
from .media_storage import MediaStorage, owner_key
from .repositories.edit_transaction import TaskCancelled
from .utils.async_helpers import run_in_thread
from .youtube_proxy import base_proxy_params, capped_height, extract_video_info, pick_audio_format, proxy_configured
from .youtube_utils import _build_info_options, canonical_youtube_url

LIVE_CAPTURE_SECONDS = 120
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp", ".intranet")


@dataclass(frozen=True)
class LiveCaptureDiagnostic:
    """Classified diagnostic information for a live capture attempt."""
    stage: str  # metadata, playlist, segment, mux, probe, timeout, quota, close, cancel
    cause: str  # classified cause identifier
    message: str  # user-safe error message
    stderr_tail: str = ""  # sanitized stderr lines
    elapsed_seconds: float = 0.0
    returncode: int | None = None
    actual_duration: float = 0.0
    expected_seconds: float = 0.0


class LiveCaptureError(ValueError):
    """A live broadcast could not be recorded."""

    def __init__(self, message: str, diagnostic: LiveCaptureDiagnostic | None = None):
        super().__init__(message)
        self.diagnostic = diagnostic
        self.stage = diagnostic.stage if diagnostic else "unknown"
        self.cause = diagnostic.cause if diagnostic else "unknown"
        self.details = diagnostic.stderr_tail if diagnostic else ""


def sanitize_diagnostic_text(text: str) -> str:
    """Strip signed tokens, query parameters, proxy credentials, and private paths."""
    if not text:
        return ""
    # Redact query strings from URLs
    text = re.sub(r'(https?://[^\s"\'<>]+?\?)[^\s"\'<>]+', r"\1[redacted]", text)
    # Redact proxy credentials in URLs
    text = re.sub(r'(https?://)[^:\s/@]+:[^@\s/]+@', r"\1[redacted]@", text)
    # Redact authorization headers
    text = re.sub(r'(Authorization:\s*(?:Bearer\s+)?)[^\s\r\n]+', r"\1[redacted]", text, flags=re.IGNORECASE)
    return text


def validate_stream_url(url: str, *, allow_loopback: bool = False) -> str:
    """Validate that a stream URL uses HTTPS and does not target internal/private networks (SSRF prevention)."""
    raw = (url or "").strip()
    if not raw:
        raise LiveCaptureError(
            "Stream URL is required.",
            diagnostic=LiveCaptureDiagnostic("metadata", "url_empty", "Stream URL is required."),
        )
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in ("https", "http"):
        raise LiveCaptureError(
            "Stream URL must use HTTP or HTTPS.",
            diagnostic=LiveCaptureDiagnostic("metadata", "unsupported_scheme", "Stream URL must use HTTP or HTTPS."),
        )
    if scheme == "http" and not allow_loopback:
        raise LiveCaptureError(
            "Stream URL must use HTTPS.",
            diagnostic=LiveCaptureDiagnostic("metadata", "not_https", "Stream URL must use HTTPS."),
        )
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise LiveCaptureError(
            "Stream URL has an invalid host.",
            diagnostic=LiveCaptureDiagnostic("metadata", "invalid_host", "Stream URL has an invalid host."),
        )

    if host.endswith(_BLOCKED_SUFFIXES) or (host == "localhost" and not allow_loopback):
        raise LiveCaptureError(
            "Stream URL points to a private or internal address.",
            diagnostic=LiveCaptureDiagnostic("metadata", "private_address", "Stream URL points to a private or internal address."),
        )

    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None

    if literal is not None:
        if allow_loopback and literal.is_loopback:
            return raw
        if not literal.is_global or literal.is_private or literal.is_reserved or literal.is_loopback or literal.is_link_local:
            raise LiveCaptureError(
                "Stream URL points to a private or internal address.",
                diagnostic=LiveCaptureDiagnostic("metadata", "private_address", "Stream URL points to a private or internal address."),
            )
    elif not allow_loopback:
        try:
            for info in socket.getaddrinfo(host, None, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM):
                sockaddr = info[4]
                ip = ipaddress.ip_address(sockaddr[0])
                if not ip.is_global or ip.is_private or ip.is_reserved or ip.is_loopback or ip.is_link_local:
                    raise LiveCaptureError(
                        "Stream URL resolves to a private or internal address.",
                        diagnostic=LiveCaptureDiagnostic("metadata", "private_address", "Stream URL resolves to a private or internal address."),
                    )
        except socket.gaierror:
            pass
    return raw


def classify_ffmpeg_failure(
    stderr_lines: list[str],
    returncode: int | None,
    *,
    actual_duration: float = 0.0,
    expected_seconds: float = 0.0,
    file_size: int = 0,
    max_bytes: int = 0,
    elapsed: float = 0.0,
    timed_out: bool = False,
    cancelled: bool = False,
) -> LiveCaptureDiagnostic:
    """Classify an FFmpeg live recording failure by stage, cause, and safe user message."""
    tail = "\n".join(stderr_lines[-20:])
    joined = "\n".join(stderr_lines).lower()

    if cancelled:
        return LiveCaptureDiagnostic("cancel", "user_cancelled", "Capture was cancelled.", tail, elapsed, returncode, actual_duration, expected_seconds)

    if timed_out:
        return LiveCaptureDiagnostic("timeout", "deadline_exceeded", "The live broadcast stopped sending video before the capture finished.", tail, elapsed, returncode, actual_duration, expected_seconds)

    if max_bytes > 0 and file_size >= max_bytes:
        return LiveCaptureDiagnostic("quota", "file_size_limit", "The live recording reached the server's download size limit.", tail, elapsed, returncode, actual_duration, expected_seconds)

    # Muxer errors
    if "non monotonically increasing dts" in joined or "invalid dts" in joined:
        return LiveCaptureDiagnostic("mux", "non_monotonic_dts", "The live broadcast experienced a stream discontinuity or timestamp reset.", tail, elapsed, returncode, actual_duration, expected_seconds)
    if "error while writing stream" in joined or "muxer failed" in joined or "error opening output" in joined:
        return LiveCaptureDiagnostic("mux", "muxer_error", "Failed to package the live stream into an MP4 container.", tail, elapsed, returncode, actual_duration, expected_seconds)

    # Segment errors
    if "error when loading first segment" in joined:
        return LiveCaptureDiagnostic("segment", "first_segment_failed", "Could not load the first live stream segment.", tail, elapsed, returncode, actual_duration, expected_seconds)
    if "failed to open segment" in joined or ("segment" in joined and ("403" in joined or "404" in joined)):
        return LiveCaptureDiagnostic("segment", "segment_download_failed", "Failed to download a live video segment.", tail, elapsed, returncode, actual_duration, expected_seconds)

    # Playlist errors
    if "403 forbidden" in joined or "access denied" in joined:
        return LiveCaptureDiagnostic("playlist", "http_403_forbidden", "Access to the live broadcast stream was forbidden.", tail, elapsed, returncode, actual_duration, expected_seconds)
    if "404 not found" in joined:
        return LiveCaptureDiagnostic("playlist", "http_404_not_found", "The live broadcast stream playlist was not found.", tail, elapsed, returncode, actual_duration, expected_seconds)
    if "connection timed out" in joined or "connection refused" in joined or "temporary failure in name resolution" in joined:
        return LiveCaptureDiagnostic("playlist", "network_timeout", "Connection to the live broadcast timed out.", tail, elapsed, returncode, actual_duration, expected_seconds)
    if "failed to reload playlist" in joined:
        return LiveCaptureDiagnostic("playlist", "reload_failed", "Failed to reload the rolling live broadcast playlist.", tail, elapsed, returncode, actual_duration, expected_seconds)

    # Probe validation errors (if process returned 0 or completed)
    if returncode == 0:
        if not math.isfinite(actual_duration) or actual_duration <= 0:
            return LiveCaptureDiagnostic("probe", "invalid_duration", "The recorded live video duration could not be determined.", tail, elapsed, returncode, actual_duration, expected_seconds)
        min_allowed = max(2.0, expected_seconds - (2.0 if expected_seconds <= 10 else 5.0))
        max_allowed = expected_seconds + (1.0 if expected_seconds <= 10 else 5.0)
        if expected_seconds > 0 and actual_duration < min_allowed:
            return LiveCaptureDiagnostic("probe", "duration_too_short", "The live broadcast did not provide enough video to finish the capture.", tail, elapsed, returncode, actual_duration, expected_seconds)
        if expected_seconds > 0 and actual_duration > max_allowed:
            return LiveCaptureDiagnostic("probe", "duration_too_long", "The recorded live video exceeded the requested duration window.", tail, elapsed, returncode, actual_duration, expected_seconds)

    # Generic process exit
    if returncode != 0:
        return LiveCaptureDiagnostic("close", "ffmpeg_exit_nonzero", "Could not download the live broadcast. Check that it is still streaming and try again.", tail, elapsed, returncode, actual_duration, expected_seconds)

    return LiveCaptureDiagnostic("unknown", "unknown", "An unknown error occurred during live stream capture.", tail, elapsed, returncode, actual_duration, expected_seconds)


async def _drain_stderr(stream: asyncio.StreamReader, lines: deque) -> None:
    """Continuously drain subprocess stderr into a bounded deque without pipe deadlock."""
    try:
        while not stream.at_eof():
            line = await stream.readline()
            if not line:
                break
            decoded = line.decode("utf-8", errors="replace").rstrip()
            sanitized = sanitize_diagnostic_text(decoded)
            lines.append(sanitized)
    except Exception:
        pass


def probe_media_stream_info(path: Path) -> dict:
    """Read stream and format timing from ffprobe."""
    command = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,start_time,size:stream=index,codec_type,codec_name,start_time,duration",
        "-of", "json", str(path),
    ]
    res = subprocess.run(command, capture_output=True, text=True, timeout=15)
    if res.returncode != 0:
        raise LiveCaptureError(
            "Failed to probe recorded media.",
            diagnostic=LiveCaptureDiagnostic("probe", "ffprobe_failed", "Failed to probe recorded media.", sanitize_diagnostic_text(res.stderr)),
        )
    try:
        data = json.loads(res.stdout)
    except Exception as exc:
        raise LiveCaptureError(
            "Failed to parse probe JSON output.",
            diagnostic=LiveCaptureDiagnostic("probe", "invalid_probe_json", str(exc)),
        ) from exc
    return data


def verify_and_normalize_media(
    path: Path, expected_seconds: float, *, tolerance_seconds: float = 5.0,
) -> dict:
    """Verify video/audio presence, duration, near-zero start, and A/V sync (<100ms offset)."""
    info = probe_media_stream_info(path)
    streams = info.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]

    if not v_streams:
        raise LiveCaptureError(
            "Recorded media has no video stream.",
            diagnostic=LiveCaptureDiagnostic("probe", "missing_video_stream", "Recorded media has no video stream."),
        )
    if not a_streams:
        raise LiveCaptureError(
            "Recorded media has no audio stream.",
            diagnostic=LiveCaptureDiagnostic("probe", "missing_audio_stream", "Recorded media has no audio stream."),
        )

    format_info = info.get("format", {})
    try:
        duration = float(format_info.get("duration", 0.0))
    except (ValueError, TypeError):
        duration = 0.0

    if not math.isfinite(duration) or duration <= 0:
        raise LiveCaptureError(
            "Recorded media duration is invalid.",
            diagnostic=LiveCaptureDiagnostic("probe", "invalid_duration", "Recorded media duration is invalid.", actual_duration=duration),
        )

    min_allowed = max(2.0, expected_seconds - (2.0 if expected_seconds <= 10 else tolerance_seconds))
    max_allowed = expected_seconds + (1.0 if expected_seconds <= 10 else tolerance_seconds)
    if expected_seconds > 0 and (duration < min_allowed or duration > max_allowed):
        cause = "duration_too_short" if duration < min_allowed else "duration_too_long"
        raise LiveCaptureError(
            "The live broadcast did not provide enough video to finish the capture.",
            diagnostic=LiveCaptureDiagnostic("probe", cause, "The live broadcast did not provide enough video to finish the capture.", actual_duration=duration, expected_seconds=expected_seconds),
        )

    try:
        v_start = float(v_streams[0].get("start_time", 0.0) or 0.0)
    except (ValueError, TypeError):
        v_start = 0.0
    try:
        a_start = float(a_streams[0].get("start_time", 0.0) or 0.0)
    except (ValueError, TypeError):
        a_start = 0.0

    av_offset = abs(v_start - a_start)
    if av_offset > 0.1:  # 100 ms limit from benchmark
        raise LiveCaptureError(
            f"Relative A/V sync offset exceeds 100ms ({av_offset * 1000:.1f}ms).",
            diagnostic=LiveCaptureDiagnostic("probe", "av_sync_exceeded", f"A/V offset {av_offset * 1000:.1f}ms exceeds 100ms threshold."),
        )

    try:
        format_start = float(format_info.get("start_time", 0.0) or 0.0)
    except (ValueError, TypeError):
        format_start = 0.0

    if format_start > 0.1 or v_start > 0.1 or a_start > 0.1:
        normalized_path = path.with_name(f"{path.stem}-normalized{path.suffix}")
        remux_res = subprocess.run([
            "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
            "-i", str(path), "-c", "copy", "-avoid_negative_ts", "make_zero",
            str(normalized_path),
        ], capture_output=True, text=True, timeout=60)
        if remux_res.returncode == 0 and normalized_path.exists():
            normalized_path.replace(path)
            info = probe_media_stream_info(path)
            format_info = info.get("format", {})
            duration = float(format_info.get("duration", 0.0))
            format_start = float(format_info.get("start_time", 0.0) or 0.0)

    return {
        "duration": duration,
        "video_codec": v_streams[0].get("codec_name"),
        "audio_codec": a_streams[0].get("codec_name"),
        "av_offset_ms": av_offset * 1000,
        "format_start": format_start,
    }


class BoundedResolver:
    """Resolve stream formats with a deadline and killable lifecycle."""

    def __init__(self, timeout: float = 35.0):
        self.timeout = timeout
        self._cancelled = False
        self._lock = threading.Lock()

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    async def resolve(
        self,
        url: str,
        platform: str,
        broadcast_id: str,
        max_height: int,
        *,
        proxy_options: dict | None = None,
        should_cancel = None,
    ) -> dict:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout

        def worker():
            if self.is_cancelled:
                raise TaskCancelled()
            return _resolve_hls(
                url, platform, broadcast_id, max_height,
                proxy_options=proxy_options,
            )

        task = asyncio.create_task(run_in_thread(worker))
        try:
            while not task.done():
                if should_cancel and await should_cancel():
                    self.cancel()
                    task.cancel()
                    raise TaskCancelled()
                remaining = deadline - loop.time()
                if remaining <= 0:
                    self.cancel()
                    task.cancel()
                    raise LiveCaptureError(
                        "Timed out resolving live broadcast formats.",
                        diagnostic=LiveCaptureDiagnostic("metadata", "timeout", "Timed out resolving live broadcast formats."),
                    )
                with suppress(TimeoutError):
                    return await asyncio.wait_for(asyncio.shield(task), min(1.0, remaining))
            return await task
        finally:
            if not task.done():
                self.cancel()
                task.cancel()


def is_live_broadcast(info: dict) -> bool:
    return info.get("is_live") is True or info.get("live_status") == "is_live"


def _resolve_hls(url: str, platform: str, broadcast_id: str, max_height: int, *, proxy_options: dict | None = None) -> dict:
    if platform == "youtube":
        url = canonical_youtube_url(url)
        if not url:
            raise LiveCaptureError(
                "Invalid YouTube live video link.",
                diagnostic=LiveCaptureDiagnostic("metadata", "invalid_url", "Invalid YouTube live video link."),
            )
        options = _build_info_options()
    else:
        from .stream_source import detect_stream_source

        _, kind, channel = detect_stream_source(url)
        if kind != "live":
            raise LiveCaptureError(
                "Invalid Twitch live channel link.",
                diagnostic=LiveCaptureDiagnostic("metadata", "invalid_url", "Invalid Twitch live channel link."),
            )
        url = f"https://www.twitch.tv/{channel}"
        options = {}
    options["proxy"] = ""
    options.update(proxy_options or {})
    options.update(
        socket_timeout=10, retries=1, live_from_start=False,
        no_warnings=True, noplaylist=True, format="all", _youtube_deadline=time.monotonic() + 35,
    )
    info = extract_video_info(url, options)
    if not is_live_broadcast(info) or str(info.get("id")) != broadcast_id:
        raise LiveCaptureError(
            "This broadcast has ended or changed. Submit the current live link to capture it.",
            diagnostic=LiveCaptureDiagnostic("metadata", "broadcast_ended", "This broadcast has ended or changed. Submit the current live link to capture it."),
        )
    if (info.get("age_limit") or 0) >= 18:
        raise LiveCaptureError(
            "This live broadcast is age restricted.",
            diagnostic=LiveCaptureDiagnostic("metadata", "age_restricted", "This live broadcast is age restricted."),
        )
    allow_loopback = bool(os.environ.get("PYTEST_CURRENT_TEST")) or getattr(get_config(), "allow_loopback_streams", False)
    formats = [
        fmt for fmt in info.get("formats", [])
        if fmt.get("protocol") in {"m3u8", "m3u8_native"}
        and urlsplit(fmt.get("url") or "").scheme in ({"https", "http"} if allow_loopback else {"https"})
        and not any(char in fmt["url"] for char in ('"', "\r", "\n"))
    ]
    safe_formats = []
    for fmt in formats:
        try:
            validate_stream_url(fmt["url"], allow_loopback=allow_loopback)
            safe_formats.append(fmt)
        except LiveCaptureError:
            continue
    formats = safe_formats
    video_formats = [
        fmt for fmt in formats
        if fmt.get("vcodec") != "none" and 0 < (fmt.get("height") or 0) <= max_height
    ]
    if video_formats:
        video = video_formats[-1]
        if video.get("acodec") != "none":
            return video
        audio = pick_audio_format(formats, modest=False, source_language=info.get("language"))
        if audio:
            try:
                validate_stream_url(audio["url"], allow_loopback=allow_loopback)
                return {**video, "audio_url": audio["url"]}
            except LiveCaptureError:
                pass
        for video in reversed(video_formats[:-1]):
            if video.get("acodec") != "none":
                return video
    raise LiveCaptureError(
        "This live broadcast has no supported audio and video stream.",
        diagnostic=LiveCaptureDiagnostic("metadata", "no_supported_stream", "This live broadcast has no supported audio and video stream."),
    )


def _hls_input(fmt: dict) -> str:
    if not fmt.get("audio_url"):
        return fmt["url"]
    # Give FFmpeg a single HLS program so it opens the separate YouTube
    # renditions together and keeps their segment timestamps aligned.
    playlist = (
        "#EXTM3U\n#EXT-X-VERSION:3\n"
        '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Main",DEFAULT=YES,'
        f'AUTOSELECT=YES,URI="{fmt["audio_url"]}"\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=1,AUDIO="audio"\n'
        f'{fmt["url"]}\n'
    )
    return f"data:application/vnd.apple.mpegurl;base64,{b64encode(playlist.encode()).decode()}"


@cache
def _hls_extension_options() -> list[str]:
    # YouTube can serve extensionless segments. Keep the network protocol
    # allowlist even on FFmpeg builds with stricter HLS extension checks.
    help_text = subprocess.run(
        ["ffmpeg", "-hide_banner", "-h", "demuxer=hls"],
        capture_output=True, text=True, timeout=5, check=True,
    ).stdout
    return ["-allowed_extensions", "ALL", *(["-extension_picky", "0"] if "-extension_picky" in help_text else [])]


async def record_hls(
    fmt: dict, path: Path, seconds: int, max_bytes: int, should_cancel=None, *, proxy: str = "",
) -> None:
    """Let FFmpeg follow the rolling HLS playlist from its live edge."""
    headers = "".join(
        f"{name}: {value}\r\n" for name, value in (fmt.get("http_headers") or {}).items()
        if name.lower() in {"user-agent", "referer", "origin"} and "\r" not in value and "\n" not in value
    )
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds + 45
    start_time = loop.time()
    # FFmpeg's HTTPS transport reads http_proxy for every playlist and fragment.
    env = {key: value for key, value in os.environ.items() if not key.lower().endswith("_proxy")}
    if proxy:
        env["http_proxy"] = proxy
    extension_options = await run_in_thread(_hls_extension_options)
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-loglevel", "warning", "-rw_timeout", "15000000",
        "-protocol_whitelist", "http,https,tcp,tls,crypto,httpproxy,data",
        "-f", "hls", "-live_start_index", "-1", *extension_options,
        *(["-headers", headers] if headers and not fmt.get("audio_url") else []),
        "-i", _hls_input(fmt), "-map", "0:v:0", "-map", "0:a:0", "-t", str(seconds),
        "-fs", str(max_bytes), "-c", "copy",
        "-avoid_negative_ts", "make_zero", "-fflags", "+genpts+discardcorrupt",
        str(path),
        env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    stderr_lines: deque[str] = deque(maxlen=100)
    drain_task = asyncio.create_task(_drain_stderr(process.stderr, stderr_lines))
    timed_out = False
    cancelled = False
    try:
        while process.returncode is None:
            if should_cancel and await should_cancel():
                cancelled = True
                raise TaskCancelled()
            remaining = deadline - loop.time()
            if remaining <= 0:
                timed_out = True
                raise LiveCaptureError(
                    "The live broadcast stopped sending video before the capture finished.",
                    diagnostic=LiveCaptureDiagnostic(
                        "timeout", "deadline_exceeded",
                        "The live broadcast stopped sending video before the capture finished.",
                        elapsed_seconds=loop.time() - start_time,
                    ),
                )
            with suppress(TimeoutError):
                await asyncio.wait_for(process.wait(), min(1.0, remaining))
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()
        with suppress(Exception):
            await drain_task

    elapsed = loop.time() - start_time
    file_size = path.stat().st_size if path.is_file() else 0
    actual = 0.0
    if path.is_file() and file_size > 0:
        try:
            actual = await run_in_thread(ffprobe_duration, path)
        except RuntimeError:
            actual = 0.0

    min_allowed = max(2.0, seconds - (2.0 if seconds <= 10 else 5.0))
    max_allowed = seconds + (1.0 if seconds <= 10 else 5.0)

    if process.returncode != 0 or not path.is_file() or file_size >= max_bytes or not (
        math.isfinite(actual) and min_allowed <= actual <= max_allowed
    ):
        diagnostic = classify_ffmpeg_failure(
            list(stderr_lines), process.returncode,
            actual_duration=actual, expected_seconds=seconds,
            file_size=file_size, max_bytes=max_bytes,
            elapsed=elapsed, timed_out=timed_out, cancelled=cancelled,
        )
        raise LiveCaptureError(diagnostic.message, diagnostic=diagnostic)


async def capture_live_stream(
    url: str, platform: str, broadcast_id: str, path: Path, seconds: int, *,
    task_id: str, max_height: int | None = None, should_cancel=None,
) -> None:
    config = get_config()
    height = min(capped_height(config=config), max_height or 1080)
    routes = [{}]
    if proxy_configured(config):
        proxy_options = base_proxy_params(task_id, broadcast_id, config)
        # FFmpeg's live HLS transport supports an HTTP CONNECT proxy.
        if urlsplit(proxy_options["proxy"]).scheme == "http":
            routes.insert(0 if platform == "youtube" else 1, proxy_options)
    last_diagnostic: LiveCaptureDiagnostic | None = None
    resolver = BoundedResolver(timeout=35.0)
    for route in routes:
        if should_cancel and await should_cancel():
            resolver.cancel()
            raise TaskCancelled()
        try:
            fmt = await resolver.resolve(
                url, platform, broadcast_id, height, proxy_options=route, should_cancel=should_cancel,
            )
        except LiveCaptureError as exc:
            last_diagnostic = exc.diagnostic
            if len(routes) == 1:
                raise
            continue
        except Exception:
            continue
        try:
            await record_hls(
                fmt, path, seconds, min(config.youtube_download_max_bytes, config.max_video_upload_bytes),
                should_cancel, proxy=route.get("proxy", ""),
            )
            return
        except LiveCaptureError as exc:
            last_diagnostic = exc.diagnostic
            if len(routes) == 1:
                raise
            continue
    raise LiveCaptureError(
        last_diagnostic.message if last_diagnostic else "Could not open the live broadcast. Check that it is still streaming and try again.",
        diagnostic=last_diagnostic,
    )


def live_upload_url(storage: MediaStorage, user_id: str, task_id: str) -> str:
    if storage.enabled:
        return f"upload://s3/{owner_key(user_id)}/{task_id}/live.mp4"
    return f"upload://live-{task_id}.mp4"


async def materialize_live_upload(
    url: str, platform: str, broadcast_id: str, user_id: str, task_id: str, *,
    max_height: int | None, should_cancel,
) -> str:
    storage = MediaStorage()
    upload_url = live_upload_url(storage, user_id, task_id)
    temp_dir = Path(get_config().temp_dir)
    originals = temp_dir / "uploads"
    originals.mkdir(parents=True, exist_ok=True)
    if storage.enabled:
        reference = storage.source_reference(upload_url)
        if await run_in_thread(storage.exists, reference):
            return upload_url
    else:
        destination = originals / upload_url.removeprefix("upload://")
        if destination.is_file():
            return upload_url

    with tempfile.TemporaryDirectory(prefix="live-capture-", dir=originals) as directory:
        path = Path(directory) / "live.mp4"
        await capture_live_stream(
            url, platform, broadcast_id, path, LIVE_CAPTURE_SECONDS,
            task_id=task_id, max_height=max_height, should_cancel=should_cancel,
        )
        if should_cancel and await should_cancel():
            raise TaskCancelled()
        if storage.enabled:
            await run_in_thread(storage.upload_file, path, storage.parse(reference))
        else:
            path.replace(destination)
    return upload_url
