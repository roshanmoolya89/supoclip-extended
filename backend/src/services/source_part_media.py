"""Resolve one part to a zero-based file on the worker that will render it."""

import asyncio
from contextlib import suppress
import logging
from pathlib import Path
import shutil

from sqlalchemy import text

from ..config import get_config
from ..database import AsyncSessionLocal
from ..media.ffmpeg import ffprobe_duration
from ..media_storage import MediaStorage
from ..repositories.session_lock_connection import session_lock_connection
from ..source_parts import SOURCE_DURATION_TOLERANCE, SourcePart, offset_clip_segment, verified_part_end
from ..stream_source import StreamSourceError, cleanup_stream_task, download_stream_part, download_stream_video
from ..stream_transfer import run_stream_download
from ..utils.async_helpers import run_in_thread
from ..youtube_proxy import ByteBudget, DownloadBudgetExceeded, PartialDownloadUnavailable, download_audio_section
from ..youtube_rate_limit import YouTubeRateLimited, YouTubeSignInRequired
from ..youtube_source import (
    CachedPiece, TimeMap, TimeSpan, assemble_timeline, is_youtube_work_path, load_time_map,
    materialize_clip_source, merge_ranges, ranges_from_segments, save_time_map,
)
from ..youtube_utils import get_youtube_video_id

logger = logging.getLogger(__name__)


async def _cut(source: str, output: Path, start: float, length: float, should_cancel, *, audio_only=False) -> Path:
    codecs = (
        ["-map", "0:a:0", "-c:a", "flac", "-ac", "1", "-ar", "16000"] if audio_only else
        ["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-threads", "2", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    )
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-loglevel", "error", "-rw_timeout", "60000000",
        "-ss", str(start), "-i", source, "-t", str(length),
        *codecs,
        str(output), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    finished = asyncio.create_task(process.wait())
    try:
        while not finished.done():
            await asyncio.wait({finished}, timeout=1)
            if should_cancel and await should_cancel():
                raise ValueError("Task cancelled")
        if await finished or not output.is_file():
            raise ValueError("Could not extract the selected section from this video.")
        return output
    finally:
        if not finished.done():
            with suppress(ProcessLookupError):
                process.kill()
            await finished


async def _cut_from_original(source: str, output: Path, part: SourcePart, duration: int, should_cancel) -> Path:
    try:
        actual_duration = await run_in_thread(ffprobe_duration, source)
    except RuntimeError:
        raise ValueError("Could not verify the selected video's duration.") from None
    end = verified_part_end(part, duration, actual_duration)
    return await _cut(source, output, part.start, end - part.start, should_cancel)


async def materialize_youtube_part_audio(
    url: str, part: SourcePart, task_id: str, workspace: Path, budget: ByteBudget, should_cancel,
) -> Path:
    path, start, end = await run_in_thread(
        download_audio_section, url, get_youtube_video_id(url), part.start, part.end, workspace / "fragments",
        task_id=task_id, budget=budget,
    )
    try:
        if start > part.start + .15 or end < part.end - SOURCE_DURATION_TOLERANCE:
            raise PartialDownloadUnavailable("Audio does not cover the selected source range")
        output = await _cut(str(path), workspace / "analysis.flac", max(0, part.start - start),
                            min(part.end, end) - part.start, should_cancel, audio_only=True)
        actual = await run_in_thread(ffprobe_duration, output)
        if not actual or abs(actual - part.duration) > SOURCE_DURATION_TOLERANCE:
            raise PartialDownloadUnavailable("Downloaded audio did not match the selected source range")
        return output
    finally:
        path.unlink(missing_ok=True)


async def materialize_youtube_part_highlights(
    url: str, part: SourcePart, task_id: str, workspace: Path, budget: ByteBudget,
    duration: int, quality: str | None, segments: list[dict],
) -> Path | None:
    path = await run_in_thread(
        materialize_clip_source, url, get_youtube_video_id(url),
        [offset_clip_segment(segment, part.start) for segment in segments],
        task_id=task_id, duration=duration, quality=quality, budget=budget, padding=0, allow_direct=True,
    )
    mapping = await run_in_thread(load_time_map, path)
    if not mapping:
        # The cache already holds the original. The ordinary part resolver can cut it.
        return None
    output = workspace / "highlights.mp4"
    try:
        await run_in_thread(shutil.move, path, output)
        part_map = TimeMap(tuple(
            TimeSpan(span.original_start - part.start, span.original_end - part.start, span.local_start)
            for span in mapping.spans
        ))
        await run_in_thread(save_time_map, output, part_map)
        return output
    finally:
        if is_youtube_work_path(path):
            await run_in_thread(shutil.rmtree, path.parent, True)


async def materialize_shared_youtube_highlights(
    service, batch, url, task_id, workspace: Path, quality, segments, budget: ByteBudget, should_cancel,
) -> Path:
    """Fetch the selected video with an absolute source map, including cross-part ranges."""
    duration = batch["source_duration_seconds"]
    output = workspace / "selected.mp4"
    ranges = merge_ranges(ranges_from_segments(segments), duration=duration)
    try:
        path = await run_in_thread(
            materialize_clip_source, url, get_youtube_video_id(url), segments, task_id=task_id,
            duration=duration, quality=quality, budget=budget, padding=0, allow_direct=True,
        )
    except DownloadBudgetExceeded:
        raise
    except Exception as exc:
        download_blocked = isinstance(exc, (YouTubeRateLimited, YouTubeSignInRequired))
        if not MediaStorage().enabled:
            if download_blocked:
                raise
            raise ValueError("Could not download the selected YouTube highlights. Try again or upload the video.") from None
        logger.info("Using shared original for selected YouTube highlights (%s)", type(exc).__name__)
        original = await _shared_original(
            service, batch, url, "youtube", task_id, quality, should_cancel,
            download_error=exc if download_blocked else None,
        )
        actual = await run_in_thread(ffprobe_duration, original)
        slices = []
        for index, (start, end) in enumerate(ranges):
            end = verified_part_end(SourcePart(start, end), duration, actual)
            path = await _cut(original, workspace / f"original-range-{index}.mp4", start, end - start, should_cancel)
            slices.append((CachedPiece(start, end, path), start, end))
        await run_in_thread(assemble_timeline, slices, output)
    else:
        mapping = await run_in_thread(load_time_map, path)
        if mapping:
            try:
                await run_in_thread(shutil.move, path, output)
                await run_in_thread(save_time_map, output, mapping)
            finally:
                if is_youtube_work_path(path):
                    await run_in_thread(shutil.rmtree, path.parent, True)
        else:
            actual = await run_in_thread(ffprobe_duration, path)
            original = CachedPiece(0, actual, path)
            slices = [(original, start, verified_part_end(SourcePart(start, end), duration, actual)) for start, end in ranges]
            await run_in_thread(assemble_timeline, slices, output)
    return output


async def _shared_original(
    video_service, batch, url, source_type, task_id, quality, should_cancel, *, download_error: Exception | None = None,
) -> str:
    """One whole download per batch, with a recoverable, deterministic object key."""
    storage = MediaStorage()
    if not storage.enabled:
        raise ValueError("This source could not be fetched in sections. Upload the video or configure shared media storage.")
    batch_id = batch["id"]
    key = storage.key("source-batches", batch_id, "original.mp4")
    reference = storage.reference(key)
    async with AsyncSessionLocal() as db, session_lock_connection(db) as lock:
        while not (await lock.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:batch, 77542))"), {"batch": batch_id})).scalar_one():
            await lock.commit()
            if should_cancel and await should_cancel():
                raise ValueError("Task cancelled")
            await asyncio.sleep(2)
        await lock.commit()
        if should_cancel and await should_cancel():
            raise ValueError("Task cancelled")
        if not await run_in_thread(storage.exists, reference):
            if download_error:
                raise download_error
            path = None
            try:
                if source_type in {"twitch", "kick"}:
                    path = await run_stream_download(
                        download_stream_video, url, batch["source_duration_seconds"], task_id,
                        max_duration=batch["source_limit_seconds"], operation="source-batch-original",
                        should_cancel=should_cancel,
                    )
                else:
                    path = await video_service.download_video(url, task_id=task_id, quality=quality)
                if not path:
                    raise ValueError("Could not download the original video for this batch.")
                if path.stat().st_size > get_config().youtube_download_max_bytes:
                    raise ValueError("The original video exceeds the configured download size limit.")
                actual = await run_in_thread(ffprobe_duration, path)
                verified_part_end(SourcePart(0, batch["source_duration_seconds"]), batch["source_duration_seconds"], actual)
                await run_in_thread(storage.upload_file, path, key)
            finally:
                if source_type in {"twitch", "kick"}:
                    await run_in_thread(cleanup_stream_task, task_id, "source-batch-original")
        await db.execute(text("UPDATE task_batches SET original_reference = :ref WHERE id = :batch"), {"ref": reference, "batch": batch_id})
        await db.commit()
    return await run_in_thread(storage.signed_url, reference, "original.mp4", expires_in=21600)


async def materialize_source_part(
    video_service, batch, part: SourcePart, url: str, source_type: str, task_id: str,
    workspace: Path, quality, resolution, should_cancel, *, budget: ByteBudget | None = None,
) -> Path:
    duration = batch["source_duration_seconds"]
    output = workspace / "part.mp4"
    selected = None
    if source_type == "video_url":
        if url.startswith("upload://s3/"):
            storage = MediaStorage()
            reference = storage.source_reference(url)
            original = await run_in_thread(storage.signed_url, reference, "original.mp4", expires_in=21600)
        else:
            original = str(await video_service.resolve_stored_upload(url))
        selected = await _cut_from_original(original, output, part, duration, should_cancel)
    elif source_type in {"twitch", "kick"}:
        try:
            selected = await run_stream_download(
                download_stream_part, url, part.start, part.end, duration, task_id,
                max_duration=batch["source_limit_seconds"], resolution=resolution, should_cancel=should_cancel,
            )
        except StreamSourceError:
            if not MediaStorage().enabled:
                raise
    elif source_type == "youtube":
        try:
            path = await run_in_thread(
                materialize_clip_source, url, get_youtube_video_id(url),
                [{"start_time": part.start, "end_time": part.end}],
                task_id=task_id, duration=duration, quality=quality, budget=budget, padding=0, allow_direct=True,
            )
        except DownloadBudgetExceeded:
            raise
        except Exception as exc:
            logger.info("Source part section fetch unavailable (%s)", type(exc).__name__)
            if not MediaStorage().enabled:
                raise ValueError("Could not download this YouTube section. Try again or upload the video.") from None
        else:
            if await run_in_thread(load_time_map, path):
                selected = path
            else:
                selected = await _cut_from_original(str(path), output, part, duration, should_cancel)

    if selected is None:
        original = await _shared_original(video_service, batch, url, source_type, task_id, quality, should_cancel)
        selected = await _cut_from_original(original, output, part, duration, should_cancel)
    if selected.parent != workspace:
        original_dir = selected.parent
        destination = workspace / selected.name
        await run_in_thread(shutil.move, selected, destination)
        if is_youtube_work_path(selected):
            await run_in_thread(shutil.rmtree, original_dir, True)
        selected = destination
    actual = await run_in_thread(ffprobe_duration, selected)
    if not actual or abs(actual - part.duration) > SOURCE_DURATION_TOLERANCE:
        raise ValueError("The downloaded part does not cover the selected source range.")
    return selected
