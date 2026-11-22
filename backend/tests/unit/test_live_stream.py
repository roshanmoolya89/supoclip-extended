from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
import subprocess
import threading
import time
from urllib.parse import urlsplit

import pytest

from src import live_stream, stream_source
from src.media.ffmpeg import ffprobe_duration


@pytest.mark.parametrize(("platform", "url", "canonical"), [
    ("youtube", "https://youtu.be/abcdefghijk?t=4", "https://www.youtube.com/watch?v=abcdefghijk"),
    ("twitch", "https://m.twitch.tv/Creator", "https://www.twitch.tv/creator"),
])
def test_resolves_current_broadcast_to_bounded_hls(monkeypatch, platform, url, canonical):
    selected = {"protocol": "m3u8_native", "url": "https://example.com/720.m3u8", "height": 720}
    formats = [
        selected,
        {**selected, "acodec": "none"},
        {**selected, "height": 1080},
        {**selected, "protocol": "http_dash_segments"},
    ]
    result = {"id": "broadcast", "is_live": True, "formats": formats}

    def extract(candidate, options):
        assert candidate == canonical
        assert options["live_from_start"] is False
        return result

    monkeypatch.setattr(live_stream, "extract_video_info", extract)
    assert live_stream._resolve_hls(url, platform, "broadcast", 720) == selected
    with pytest.raises(live_stream.LiveCaptureError, match="ended or changed"):
        live_stream._resolve_hls(url, platform, "previous", 720)


def test_resolves_youtube_live_with_separate_audio_and_video(monkeypatch):
    video = {"protocol": "m3u8_native", "url": "https://example.com/video.m3u8",
             "height": 720, "vcodec": "avc1", "acodec": "none"}
    audio = {"protocol": "m3u8_native", "url": "https://example.com/audio.m3u8", "vcodec": "none"}
    monkeypatch.setattr(live_stream, "extract_video_info", lambda *args: {
        "id": "abcdefghijk", "is_live": True, "formats": [audio, video],
    })
    assert live_stream._resolve_hls(
        "https://youtu.be/abcdefghijk", "youtube", "abcdefghijk", 720,
    ) == {**video, "audio_url": audio["url"]}


def test_twitch_preflight_returns_capture_length_and_broadcast_id(monkeypatch):
    monkeypatch.setattr(stream_source, "_extract", lambda *args, **kwargs: {
        "id": "broadcast", "title": "Channel", "description": "Title", "is_live": True,
    })
    assert stream_source.fetch_stream_info("https://twitch.tv/creator") == {
        "id": "broadcast", "title": "Title", "duration": live_stream.LIVE_CAPTURE_SECONDS, "is_live": True,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(("use_proxy", "separate"), [(False, False), (True, False), (False, True)])
async def test_records_from_live_edge_and_follows_rolling_playlist(tmp_path, use_proxy, separate):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg and ffprobe are required for live HLS")
    rendition_maps = {"video": ["-map", "0:v:0"], "audio": ["-map", "1:a:0"]} if separate else {"muxed": []}
    playlists = {}
    for rendition, maps in rendition_maps.items():
        subprocess.run([
            "ffmpeg", "-nostdin", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=14",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=14",
            *maps, "-c:v", "libx264", "-g", "25", "-preset", "ultrafast", "-c:a", "aac",
            "-f", "hls", "-hls_time", "1", "-hls_list_size", "0",
            "-hls_segment_filename", str(tmp_path / f"{rendition}-%03d.ts"), str(tmp_path / f"{rendition}.m3u8"),
        ], check=True)
        playlists[f"/{rendition}.m3u8"] = sorted(tmp_path.glob(f"{rendition}-*.ts"))

    request_paths = []
    playlist_reads = {path: 0 for path in playlists}

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.path = urlsplit(self.path).path
            request_paths.append(self.path)
            if self.path not in playlists:
                self.path += ".ts"
                return super().do_GET()
            segments = playlists[self.path]
            first = min(playlist_reads[self.path], len(segments) - 3)
            playlist_reads[self.path] += 1
            playlist = (
                "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:1\n"
                f"#EXT-X-MEDIA-SEQUENCE:{first}\n"
                + "".join(f"#EXTINF:1.0,\n{path.stem}\n" for path in segments[first:first + 3])
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(playlist)))
            self.end_headers()
            self.wfile.write(playlist)

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=tmp_path)) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            path = tmp_path / "capture.mp4"
            endpoint = f"http://127.0.0.1:{server.server_port}"
            origin = "http://example.invalid" if use_proxy else endpoint
            fmt = {"url": f"{origin}/video.m3u8" if separate else f"{origin}/muxed.m3u8"}
            if separate:
                fmt.update(audio_url=f"{origin}/audio.m3u8", http_headers={"User-Agent": "demo"})
            await live_stream.record_hls(fmt, path, 5, 10_000_000, proxy=endpoint if use_proxy else "")
        finally:
            server.shutdown()
            thread.join()

    assert 4.9 <= ffprobe_duration(path) <= 5.2
    for rendition in rendition_maps:
        assert playlist_reads[f"/{rendition}.m3u8"] > 1
        downloaded = [item for item in request_paths if item.startswith(f"/{rendition}-")]
        assert downloaded[0] == f"/{rendition}-002"
        assert f"/{rendition}-000" not in downloaded


def test_sanitize_diagnostic_text_removes_tokens_and_credentials():
    raw = (
        "Opening 'https://video-weaver.sjc01.hls.ttvnw.net/v1/playlist/abc.m3u8?token=ey12345&sig=abcdef' for reading\n"
        "Via proxy: http://testuser:supersecretpass@proxy.example.com:8080\n"
        "Sending header Authorization: Bearer secret-oauth-token-123\n"
    )
    sanitized = live_stream.sanitize_diagnostic_text(raw)
    assert "token=ey12345" not in sanitized
    assert "sig=abcdef" not in sanitized
    assert "supersecretpass" not in sanitized
    assert "secret-oauth-token-123" not in sanitized
    assert "https://video-weaver.sjc01.hls.ttvnw.net/v1/playlist/abc.m3u8?[redacted]" in sanitized
    assert "http://[redacted]@proxy.example.com:8080" in sanitized
    assert "Authorization: Bearer [redacted]" in sanitized


@pytest.mark.parametrize(("stderr_sample", "kwargs", "expected_stage", "expected_cause"), [
    ("[mp4 @ 0x123] Application provided invalid, non monotonically increasing dts to muxer in stream 0: 100 >= 100", {"returncode": 1}, "mux", "non_monotonic_dts"),
    ("Error while writing stream 0: Invalid argument", {"returncode": 1}, "mux", "muxer_error"),
    ("Error when loading first segment 'https://example.com/0.ts'", {"returncode": 1}, "segment", "first_segment_failed"),
    ("Failed to open segment 3: HTTP error 404 Not Found", {"returncode": 1}, "segment", "segment_download_failed"),
    ("Opening 'https://example.com/live.m3u8' failed: 403 Forbidden", {"returncode": 1}, "playlist", "http_403_forbidden"),
    ("Cannot find playlist: 404 Not Found", {"returncode": 1}, "playlist", "http_404_not_found"),
    ("Connection timed out waiting for manifest update", {"returncode": 1}, "playlist", "network_timeout"),
    ("Failed to reload playlist 'https://example.com/live.m3u8'", {"returncode": 1}, "playlist", "reload_failed"),
    ("", {"returncode": 0, "actual_duration": 10.0, "expected_seconds": 120.0}, "probe", "duration_too_short"),
    ("", {"returncode": 0, "actual_duration": 135.0, "expected_seconds": 120.0}, "probe", "duration_too_long"),
    ("", {"returncode": 0, "actual_duration": 0.0, "expected_seconds": 120.0}, "probe", "invalid_duration"),
    ("", {"returncode": 1, "timed_out": True}, "timeout", "deadline_exceeded"),
    ("", {"returncode": 1, "cancelled": True}, "cancel", "user_cancelled"),
    ("", {"returncode": 1, "file_size": 2000, "max_bytes": 1000}, "quota", "file_size_limit"),
    ("Unknown unhandled error occurred", {"returncode": 1}, "close", "ffmpeg_exit_nonzero"),
])
def test_classify_ffmpeg_failure_categories(stderr_sample, kwargs, expected_stage, expected_cause):
    diag = live_stream.classify_ffmpeg_failure([stderr_sample] if stderr_sample else [], **kwargs)
    assert diag.stage == expected_stage
    assert diag.cause == expected_cause


def test_validate_stream_url_ssrf_protection():
    # Public https URL passes
    assert live_stream.validate_stream_url("https://video-weaver.sjc01.hls.ttvnw.net/live.m3u8")

    # Plain http fails when allow_loopback=False
    with pytest.raises(live_stream.LiveCaptureError, match="must use HTTPS"):
        live_stream.validate_stream_url("http://video-weaver.sjc01.hls.ttvnw.net/live.m3u8", allow_loopback=False)

    # Empty URL fails
    with pytest.raises(live_stream.LiveCaptureError, match="URL is required"):
        live_stream.validate_stream_url("")

    # Private IP literals fail
    for blocked_ip in ("10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254", "127.0.0.1"):
        with pytest.raises(live_stream.LiveCaptureError, match="private or internal address"):
            live_stream.validate_stream_url(f"https://{blocked_ip}/stream.m3u8", allow_loopback=False)

    # Blocked hostname suffixes fail
    for blocked_host in ("metadata.google.internal", "service.local", "router.lan", "dev.localhost"):
        with pytest.raises(live_stream.LiveCaptureError, match="private or internal address"):
            live_stream.validate_stream_url(f"https://{blocked_host}/stream.m3u8", allow_loopback=False)

    # Loopback passes when allow_loopback=True
    assert live_stream.validate_stream_url("http://127.0.0.1:8000/stream.m3u8", allow_loopback=True)


@pytest.mark.asyncio
async def test_bounded_resolver_timeout_and_cancellation(monkeypatch):
    resolver = live_stream.BoundedResolver(timeout=0.05)

    def slow_extract(*args, **kwargs):
        time.sleep(0.5)
        return {"id": "test", "is_live": True, "formats": []}

    monkeypatch.setattr(live_stream, "extract_video_info", slow_extract)

    # Test timeout
    with pytest.raises(live_stream.LiveCaptureError) as exc_info:
        await resolver.resolve("https://twitch.tv/creator", "twitch", "test", 720)
    assert exc_info.value.diagnostic.stage == "metadata"
    assert exc_info.value.diagnostic.cause == "timeout"
    assert resolver.is_cancelled

    # Test cancellation
    resolver2 = live_stream.BoundedResolver(timeout=10.0)
    async def cancel_immediately():
        return True

    with pytest.raises(live_stream.TaskCancelled):
        await resolver2.resolve("https://twitch.tv/creator", "twitch", "test", 720, should_cancel=cancel_immediately)
    assert resolver2.is_cancelled


def test_verify_and_normalize_media_validation(tmp_path):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg and ffprobe are required")

    # Generate a normal media file with video and audio
    normal_file = tmp_path / "normal.mp4"
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=3",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        "-c:v", "libx264", "-c:a", "aac", str(normal_file),
    ], check=True)

    result = live_stream.verify_and_normalize_media(normal_file, 3.0)
    assert 2.8 <= result["duration"] <= 3.2
    assert result["video_codec"] == "h264"
    assert result["audio_codec"] == "aac"
    assert result["av_offset_ms"] < 100.0

    # Video only fails audio check
    video_only = tmp_path / "video_only.mp4"
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=3",
        "-c:v", "libx264", "-an", str(video_only),
    ], check=True)

    with pytest.raises(live_stream.LiveCaptureError) as exc_info:
        live_stream.verify_and_normalize_media(video_only, 3.0)
    assert exc_info.value.diagnostic.cause == "missing_audio_stream"

    # Audio only fails video check
    audio_only = tmp_path / "audio_only.mp4"
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        "-c:a", "aac", "-vn", str(audio_only),
    ], check=True)

    with pytest.raises(live_stream.LiveCaptureError) as exc_info:
        live_stream.verify_and_normalize_media(audio_only, 3.0)
    assert exc_info.value.diagnostic.cause == "missing_video_stream"


@pytest.mark.asyncio
async def test_records_hls_with_discontinuity_and_recovers_cleanly(tmp_path):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg and ffprobe are required for live HLS")

    # Generate segments before and after a discontinuity
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=3",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        "-c:v", "libx264", "-g", "25", "-preset", "ultrafast", "-c:a", "aac",
        "-f", "hls", "-hls_time", "1", "-hls_list_size", "0",
        "-hls_segment_filename", str(tmp_path / "seg1_%03d.ts"), str(tmp_path / "p1.m3u8"),
    ], check=True)

    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=3",
        "-f", "lavfi", "-i", "sine=frequency=880:duration=3",
        "-c:v", "libx264", "-g", "25", "-preset", "ultrafast", "-c:a", "aac",
        "-f", "hls", "-hls_time", "1", "-hls_list_size", "0",
        "-hls_segment_filename", str(tmp_path / "seg2_%03d.ts"), str(tmp_path / "p2.m3u8"),
    ], check=True)

    # Build an HLS playlist containing EXT-X-DISCONTINUITY
    playlist = (
        "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:1\n#EXT-X-MEDIA-SEQUENCE:0\n"
        "#EXTINF:1.0,\nseg1_000.ts\n"
        "#EXTINF:1.0,\nseg1_001.ts\n"
        "#EXT-X-DISCONTINUITY\n"
        "#EXTINF:1.0,\nseg2_000.ts\n"
        "#EXTINF:1.0,\nseg2_001.ts\n"
        "#EXTINF:1.0,\nseg2_002.ts\n"
        "#EXT-X-ENDLIST\n"
    )
    (tmp_path / "disc.m3u8").write_text(playlist)

    class DiscontinuityHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(DiscontinuityHandler, directory=tmp_path)) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            path = tmp_path / "capture_disc.mp4"
            endpoint = f"http://127.0.0.1:{server.server_port}"
            fmt = {"url": f"{endpoint}/disc.m3u8"}
            await live_stream.record_hls(fmt, path, 4, 10_000_000)
        finally:
            server.shutdown()
            thread.join()

    assert path.is_file()
    duration = ffprobe_duration(path)
    assert 3.8 <= duration <= 4.2
    # Normalization check
    verified = live_stream.verify_and_normalize_media(path, 4.0)
    assert verified["av_offset_ms"] < 100.0


@pytest.mark.asyncio
async def test_record_hls_attaches_diagnostics_on_segment_404(tmp_path):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg and ffprobe are required for live HLS")

    # Playlist pointing to non-existent segment
    playlist = (
        "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:1\n#EXT-X-MEDIA-SEQUENCE:0\n"
        "#EXTINF:1.0,\nmissing_segment_000.ts\n"
        "#EXT-X-ENDLIST\n"
    )
    (tmp_path / "missing.m3u8").write_text(playlist)

    class MissingHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(MissingHandler, directory=tmp_path)) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            path = tmp_path / "capture_missing.mp4"
            endpoint = f"http://127.0.0.1:{server.server_port}"
            fmt = {"url": f"{endpoint}/missing.m3u8"}
            with pytest.raises(live_stream.LiveCaptureError) as exc_info:
                await live_stream.record_hls(fmt, path, 5, 10_000_000)
            err = exc_info.value
            assert err.diagnostic is not None
            assert err.diagnostic.stage in ("segment", "playlist", "close")
        finally:
            server.shutdown()
            thread.join()

