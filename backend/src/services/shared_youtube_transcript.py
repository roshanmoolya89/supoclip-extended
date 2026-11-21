"""Persist one source timeline and reuse it across the parts of a YouTube batch."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import text

from ..ai import TRANSCRIPT_ANALYSIS_CACHE_VERSION, _split_llm_name
from ..media.timeline import parse_transcript_lines, seconds_to_mmss
from ..media.transcription import format_timed_words, load_cached_transcript_data, transcribe_with_youtube_captions
from ..repositories.edit_transaction import TaskCancelled
from ..repositories.session_lock_connection import session_lock_connection
from ..repositories.task_batch_repository import (
    get_batch_source,
    read_transcript_windows,
    save_batch_highlights,
    save_transcript_window,
)
from ..source_parts import SourcePart
from ..utils.async_helpers import run_in_thread
from ..youtube_proxy import ByteBudget, DownloadBudgetExceeded
from ..youtube_rate_limit import YouTubeRateLimited, YouTubeSignInRequired
from ..youtube_source import TimeMap, TimeSpan, load_time_map, parse_clock, shift_transcript
from .gemini_highlight_batch import advance_gemini_highlights
from .source_part_media import materialize_shared_youtube_highlights, materialize_source_part, materialize_youtube_part_audio

WINDOW_SECONDS = 30 * 60
WINDOW_CONTEXT_SECONDS = 3


def absolute_window_words(words: list[dict], window: SourcePart, core: SourcePart) -> list[dict]:
    """Keep each word with the window containing its midpoint on the original timeline."""
    offset = window.start * 1000
    a, b = core.start * 1000, core.end * 1000
    return [
        {**word, "start": word["start"] + offset, "end": word["end"] + offset}
        for word in words
        if 2 * a <= word["start"] + word["end"] + 2 * offset < 2 * b
    ]


def part_highlights(segments: list[dict], part: SourcePart) -> list[dict]:
    """Give a complete clip to the part containing its midpoint."""
    owned = []
    for segment in segments:
        start = parse_clock(segment.get("start_time"))
        end = parse_clock(segment.get("end_time"))
        if start is not None and end is not None and part.start <= (start + end) / 2 < part.end:
            owned.append(segment)
    return owned


def _transcript_payload(windows: dict[int, dict], input_key: str) -> dict:
    payloads = [window["payload"] for window in windows.values() if window["input_key"] == input_key]
    words = sorted((word for payload in payloads for word in payload.get("words", [])), key=lambda word: word["start"])
    language = next((payload["language_code"] for payload in payloads if payload.get("language_code")), None)
    return {"words": words, "language_code": language, "text": "\n".join(p.get("text", "") for p in payloads)}


def _transcript_text(payload: dict) -> str:
    return format_timed_words(payload["words"]) if payload["words"] else payload["text"]


async def load_part_transcript(db, batch_id: str, part: SourcePart, input_key: str) -> tuple[str, dict]:
    windows = await read_transcript_windows(db, batch_id, start=part.start, end=part.end)
    payload = _transcript_payload(windows, input_key)
    localized = shift_transcript(payload, TimeMap((TimeSpan(part.start, part.end, 0),)))
    if not payload["words"]:
        localized["text"] = "\n".join(
            f"[{seconds_to_mmss(line['start'] - part.start)} - {seconds_to_mmss(line['end'] - part.start)}] {line['text']}"
            for line in parse_transcript_lines(payload["text"])
            if part.start <= line["start"] < line["end"] <= part.end
        )
    localized["text"] = _transcript_text(localized)
    return localized["text"], localized


async def load_render_transcript(db, batch_id: str, mapping: TimeMap, input_key: str) -> dict:
    start = int(mapping.spans[0].original_start)
    end = int(mapping.spans[-1].original_end) + 1
    payload = _transcript_payload(await read_transcript_windows(db, batch_id, start=start, end=end), input_key)
    return shift_transcript(payload, mapping)


async def prepare_shared_highlights(
    db, service, batch, *, url, task_id, processing_mode, spec, config, quality,
    performance_context, input_key, should_cancel, progress, workspace: Path,
) -> dict:
    batch_id = batch["id"]
    duration = batch["source_duration_seconds"]
    input_key = f"{input_key}:v1:{config.assembly_ai_speech_model}:{config.fast_mode_transcript_model}"

    async def check_active():
        if should_cancel and await should_cancel():
            raise TaskCancelled()
        row = await get_batch_source(db, batch_id)
        await db.commit()
        if not row or row["cancelled_at"]:
            raise TaskCancelled()
        return row["highlight_plan"]

    async with session_lock_connection(db) as lock:
        while not (await lock.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:batch, 87410))"),
                                     {"batch": batch_id})).scalar_one():
            await lock.commit()
            await check_active()
            await asyncio.sleep(1)
        await lock.commit()
        plan = await check_active()
        if "segments" in plan:
            return plan

        window_key = f"{TRANSCRIPT_ANALYSIS_CACHE_VERSION}:{input_key}:{config.llm}:{config.rerank_llm}"
        saved_windows = dict(plan.get("analysis_windows", {})) if plan.get("window_key") == window_key else {}
        provider, model = _split_llm_name(config.llm)
        use_gemini_batch = bool(plan.get("gemini_batch") or (
            config.youtube_gemini_batch_analysis and provider in {"google", "google-gla"} and model
        ))

        async def persist_batch(patch):
            await save_batch_highlights(db, batch_id, patch)
            plan.update(patch)

        async def run_batch(prompts=None):
            await advance_gemini_highlights(
                plan, api_key=config.google_api_key, model=model, batch_id=batch_id, window_key=window_key,
                clip_length=spec.clip_length, saved_windows=saved_windows, persist=persist_batch, prompts=prompts,
            )

        if plan.get("gemini_batch"):
            await run_batch()

        windows = await read_transcript_windows(db, batch_id, start=0, end=duration)
        if config.transcription_provider == "youtube_captions":
            saved = windows.get(0)
            if not saved or saved["input_key"] != input_key:
                await progress(5, "Reading YouTube captions...")
                captions = await run_in_thread(transcribe_with_youtube_captions, url, source_range=(0, duration), work_dir=workspace)
                if not captions:
                    raise ValueError("No timestamped YouTube captions were available for this recording.")
                await save_transcript_window(db, batch_id, SourcePart(0, duration), input_key, {"text": captions})
        else:
            for start in range(0, duration, WINDOW_SECONDS):
                await check_active()
                saved = windows.get(start)
                if saved and saved["input_key"] == input_key:
                    continue
                core = SourcePart(start, min(duration, start + WINDOW_SECONDS))
                window = SourcePart(max(0, core.start - WINDOW_CONTEXT_SECONDS), min(duration, core.end + WINDOW_CONTEXT_SECONDS))
                await progress(5 + int(35 * start / duration), "Transcribing the recording...")
                with TemporaryDirectory(dir=workspace) as directory:
                    scratch = Path(directory)
                    budget = ByteBudget(config.youtube_download_max_bytes, respect_rate_limits=True)
                    try:
                        media = await materialize_youtube_part_audio(url, window, task_id, scratch, budget, should_cancel)
                    except (DownloadBudgetExceeded, YouTubeRateLimited, YouTubeSignInRequired):
                        raise
                    except Exception:
                        await check_active()
                        media = await materialize_source_part(
                            service, batch, window, url, "youtube", task_id, scratch, quality, None, should_cancel, budget=budget,
                        )
                    transcript = await service.generate_transcript(media, processing_mode=processing_mode)
                    data = await run_in_thread(load_cached_transcript_data, media) or {}
                    if transcript.strip() and not data.get("words"):
                        raise ValueError("Transcription did not return the word timings required for a shared transcript.")
                    await save_transcript_window(db, batch_id, core, input_key, {
                        "words": absolute_window_words(data.get("words", []), window, core),
                        "language_code": data.get("language_code"),
                    })

        await check_active()
        rows = await read_transcript_windows(db, batch_id, start=0, end=duration)
        payload = _transcript_payload(rows, input_key)
        transcript = await run_in_thread(_transcript_text, payload)
        if not transcript.strip():
            raise ValueError("No spoken transcript was found in this recording.")

        async def save_analysis(patch):
            await save_batch_highlights(db, batch_id, {**patch, "input_key": input_key})

        write_lock = asyncio.Lock()

        async def save_window(key, value):
            async with write_lock:
                if should_cancel and await should_cancel():
                    raise TaskCancelled()
                saved_windows[key] = value
                await save_batch_highlights(db, batch_id, {"analysis_windows": saved_windows, "window_key": window_key})

        try:
            analysis, segments, limit, _ = await service._select_highlight_segments(
                video_path=None, transcript=transcript, transcript_data=payload,
                cached_analysis_json=None, performance_context=performance_context,
                clip_length=spec.clip_length, processing_mode=processing_mode, file_duration=duration,
                progress_callback=progress, should_cancel=should_cancel, runtime_config=config,
                checkpoint=plan if plan.get("input_key") == input_key else {}, save_checkpoint=save_analysis,
                instructions=spec.options.instructions, max_clips=spec.setting("max_clips"),
                saved_windows=saved_windows, save_window=save_window,
                **({"batch_windows": run_batch} if use_gemini_batch else {}),
            )
        except Exception:
            await check_active()
            raise
        await check_active()
        output = {"segments": segments[:limit], "summary": analysis.summary, "key_topics": analysis.key_topics,
                  "input_key": input_key}
        await save_batch_highlights(db, batch_id, output)
        return output


async def render_shared_part(
    db, service, batch, plan, part: SourcePart, *, url, task_id, workspace: Path, quality,
    budget: ByteBudget, should_cancel, progress, checkpoint, save_checkpoint,
) -> dict:
    transcript, transcript_data = await load_part_transcript(db, batch["id"], part, plan["input_key"])
    await save_checkpoint({"transcript": transcript, "transcript_data": transcript_data})
    frozen = "segments" in checkpoint
    segments = checkpoint["segments"] if frozen else part_highlights(plan["segments"], part)
    if not segments:
        return {"segments": [], "segments_to_render": [], "transcript": transcript,
                "summary": plan["summary"], "key_topics": plan["key_topics"]}

    await progress(65, "Downloading selected segments...")
    path = await materialize_shared_youtube_highlights(
        service, batch, url, task_id, workspace, quality, segments, budget, should_cancel,
    )
    path = await service.prepare_source(path)
    mapping = await run_in_thread(load_time_map, path)
    if not mapping:
        raise ValueError("The selected video is missing its original timestamps.")
    words = await load_render_transcript(db, batch["id"], mapping, plan["input_key"])
    await run_in_thread(path.with_suffix(".transcript_cache.json").write_text, json.dumps(words))
    if not frozen:
        segments = await run_in_thread(service._drop_static_segments, path, segments)
    await save_checkpoint({"segments": segments})
    return {"video_path": str(path), "segments": segments, "segments_to_render": segments,
            "transcript": transcript, "summary": plan["summary"], "key_topics": plan["key_topics"]}
