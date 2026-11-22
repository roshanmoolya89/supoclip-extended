"""A batch and all its jobs are committed together before dispatch to Redis."""

import json
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text
from arq.constants import in_progress_key_prefix, job_key_prefix

from ..clip_cleanup import new_task_cleanup_settings
from ..gemini_batch import WAITING_MESSAGE
from ..source_parts import SourcePart, plan_source_parts
from ..youtube_rate_limit import WAITING_MESSAGE as YOUTUBE_WAITING_MESSAGE
from ..workers.job_queue import DuplicateJobError, JobQueue
from .minute_usage_repository import refund_failed_minute_usage
from .edit_transaction import TaskCancelled
from .session_lock_connection import session_lock_connection
from .source_repository import SourceRepository
from .task_idempotency_repository import TaskIdempotencyReplay, claim_key
from .task_repository import TaskRepository
from .task_run_guard import TaskRunBusy, task_run_guard

logger = logging.getLogger(__name__)


async def create_batch(
    db, *, user_id: str, url: str, source_type: str, title: str, duration: int,
    source_limit: int, selection: dict, parts: list[SourcePart], task_options: dict,
    source_metadata: dict, charge_minutes: bool, idempotency: tuple[str, str], shared_highlights: bool = False,
) -> str:
    batch_id = str(uuid4())
    try:
        source_id = await SourceRepository.create_source(db, source_type, title, url, commit=False)
        await db.execute(text("""
            INSERT INTO task_batches (id, user_id, source_id, source_title, mode,
                source_duration_seconds, source_limit_seconds, selection, total_parts, highlight_plan)
            VALUES (:batch, :user, :source, :title, :mode, :duration, :source_limit,
                CAST(:selection AS JSONB), :total, CAST(:plan AS JSONB))
        """), {
            "batch": batch_id, "user": user_id, "source": source_id, "title": title,
            "mode": selection["mode"], "duration": duration, "source_limit": source_limit,
            "selection": json.dumps(selection), "total": len(parts), "plan": "{}" if shared_highlights else None,
        })
        for index, part in enumerate(parts):
            task_id = await TaskRepository.create_task(
                db, user_id, source_id, status="queued", source_duration_seconds=part.duration,
                charge_minutes=charge_minutes, commit=False, **task_options,
            )
            if index == 0 and not await claim_key(db, user_id, *idempotency, task_id):
                raise TaskIdempotencyReplay()
            await db.execute(text("""
                UPDATE tasks SET batch_id = :batch, part_index = :index, part_start_seconds = :start,
                    part_end_seconds = :end, source_metadata = CAST(:metadata AS JSONB)
                WHERE id = :task
            """), {
                "batch": batch_id, "index": index, "start": part.start, "end": part.end, "task": task_id,
                "metadata": json.dumps({
                    **source_metadata, "batch_id": batch_id, "batch_source_duration_seconds": duration,
                    "processing_job_id": f"{task_id}:{secrets.token_hex(16)}",
                }),
            })
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    return batch_id


async def get_batch_source(db, batch_id: str) -> dict | None:
    return (await db.execute(text("""
        SELECT id, source_duration_seconds, source_limit_seconds, cancelled_at, highlight_plan
        FROM task_batches WHERE id = :batch
    """), {"batch": batch_id})).mappings().first()


async def read_transcript_windows(db, batch_id: str, *, start: int, end: int) -> dict[int, dict]:
    rows = (await db.execute(text("""
        SELECT start_seconds, input_key, payload FROM batch_transcript_windows
        WHERE batch_id = :batch AND start_seconds < :end AND end_seconds > :start
        ORDER BY start_seconds
    """), {"batch": batch_id, "start": start, "end": end})).mappings().all()
    await db.commit()
    return {row["start_seconds"]: dict(row) for row in rows}


async def save_transcript_window(db, batch_id: str, part: SourcePart, input_key: str, payload: dict):
    result = await db.execute(text("""
        INSERT INTO batch_transcript_windows (batch_id, start_seconds, end_seconds, input_key, payload)
        SELECT id, :start, :end, :key, CAST(:payload AS JSONB) FROM task_batches
        WHERE id = :batch AND cancelled_at IS NULL
        FOR UPDATE
        ON CONFLICT (batch_id, start_seconds) DO UPDATE SET
            end_seconds = EXCLUDED.end_seconds, input_key = EXCLUDED.input_key, payload = EXCLUDED.payload
        RETURNING batch_id
    """), {"batch": batch_id, "start": part.start, "end": part.end,
            "key": input_key, "payload": json.dumps(payload)})
    if result.scalar_one_or_none() is None:
        raise TaskCancelled()
    await db.commit()


async def save_batch_highlights(db, batch_id: str, patch: dict):
    result = await db.execute(text("""
        UPDATE task_batches SET highlight_plan = CASE WHEN CAST(:patch AS JSONB) ? 'segments'
            THEN CAST(:patch AS JSONB) ELSE highlight_plan || CAST(:patch AS JSONB) END
        WHERE id = :batch AND cancelled_at IS NULL AND NOT (highlight_plan ? 'segments')
        RETURNING id
    """), {"batch": batch_id, "patch": json.dumps(patch)})
    if result.scalar_one_or_none() is None:
        raise TaskCancelled()
    await db.commit()


async def defer_batch_analysis(db, batch_id: str, task_id: str) -> bool:
    """Release the current job and let the existing outbox dispatch the next poll."""
    waiting = await db.execute(text("""
        UPDATE task_batches SET highlight_plan = highlight_plan || jsonb_build_object(
            'ai_batch_poll_at', now() + interval '60 seconds',
            'gemini_batch_poll_at', NULL)
        WHERE id = :batch AND cancelled_at IS NULL
          AND (highlight_plan->>'ai_batch' IS NOT NULL OR highlight_plan->>'gemini_batch' IS NOT NULL)
        RETURNING id
    """), {"batch": batch_id})
    if waiting.scalar_one_or_none() is None:
        await db.rollback()
        return False
    result = await db.execute(text("""
        UPDATE tasks SET status = 'queued', progress = 50, progress_message = :message,
            part_dispatched_at = NULL, updated_at = now(),
            source_metadata = source_metadata || jsonb_build_object('processing_job_id', CAST(:job AS TEXT))
        WHERE id = :task AND batch_id = :batch AND status = 'processing'
        RETURNING id
    """), {"task": task_id, "batch": batch_id,
            "message": WAITING_MESSAGE, "job": f"{task_id}:{secrets.token_hex(16)}"})
    if result.scalar_one_or_none() is None:
        await db.rollback()
        return False
    await db.commit()
    return True


@asynccontextmanager
async def batch_mutation_guard(db, batch_id: str | None):
    if not batch_id:
        yield
        return
    async with session_lock_connection(db) as connection:
        await connection.execute(text("SELECT pg_advisory_lock(hashtextextended(:batch, 61274))"), {"batch": batch_id})
        await connection.commit()
        yield


async def queue_part_retry(db, task_id: str) -> str:
    job_id = f"{task_id}:{secrets.token_hex(16)}"
    await db.execute(text("""
        UPDATE tasks SET status = 'queued', progress = 0, progress_message = 'Re-queued by user',
            part_dispatched_at = NULL, updated_at = now(),
            source_metadata = (source_metadata - 'youtube_retry_at' - 'youtube_retry_attempts')
                || jsonb_build_object('processing_job_id', CAST(:job AS TEXT))
        WHERE id = :task
    """), {"job": job_id, "task": task_id})
    await db.commit()
    return job_id


async def defer_youtube_part(db, batch_id: str, task_id: str, *, seconds: int, attempts: int) -> int | None:
    result = await db.execute(text("""
        UPDATE tasks t SET status = 'queued', progress_message = :message,
            part_dispatched_at = NULL, updated_at = now(),
            source_metadata = t.source_metadata || jsonb_build_object(
                'processing_job_id', CAST(:job AS TEXT),
                'youtube_retry_at', now() + make_interval(secs => :seconds),
                'youtube_retry_attempts', CAST(:attempts AS integer)
            )
        FROM task_batches b
        WHERE b.id = :batch AND b.cancelled_at IS NULL AND t.batch_id = b.id
            AND t.id = :task AND t.status = 'processing'
        RETURNING t.progress
    """), {"task": task_id, "batch": batch_id, "message": YOUTUBE_WAITING_MESSAGE,
           "job": f"{task_id}:{secrets.token_hex(16)}", "seconds": seconds, "attempts": attempts})
    progress = result.scalar_one_or_none()
    await db.commit()
    return progress


async def get_batch(db, user_id: str, batch_id: str) -> dict | None:
    result = await db.execute(text("""
        SELECT b.id, b.mode, b.source_title, b.source_duration_seconds, b.selection,
               b.total_parts, b.cancelled_at, b.created_at,
               (b.highlight_plan IS NOT NULL AND NOT (b.highlight_plan ? 'segments')) AS is_planning,
               ((b.highlight_plan->>'ai_batch' IS NOT NULL)
                OR (b.highlight_plan->>'gemini_batch' IS NOT NULL)) AS waiting_for_batch,
               t.id AS task_id, t.part_index, t.part_start_seconds, t.part_end_seconds,
               t.status, t.progress, t.progress_message,
               (SELECT COUNT(*) FROM generated_clips c WHERE c.task_id = t.id) AS clips_count,
               CASE WHEN t.part_dispatched_at IS NULL THEN t.source_metadata->>'youtube_retry_at' END AS youtube_retry_at
        FROM task_batches b LEFT JOIN tasks t ON t.batch_id = b.id
        WHERE b.user_id = :user AND b.id = :batch ORDER BY t.part_index
    """), {"user": user_id, "batch": batch_id})
    rows = result.mappings().all()
    if not rows:
        return None
    header = rows[0]
    requested_size = header["selection"].get("part_size_seconds", header["source_duration_seconds"])
    planned = plan_source_parts(header["selection"], header["source_duration_seconds"], requested_size)
    by_index = {row["part_index"]: row for row in rows if row["task_id"]}
    parts = []
    weighted_progress = 0
    for index, part in enumerate(planned):
        row = by_index.get(index, {})
        status = row.get("status", "deleted")
        progress = 100 if status == "completed" else (row.get("progress") or 0)
        weighted_progress += progress * part.duration
        parts.append({
            "task_id": row.get("task_id"), "part_index": index,
            "start_seconds": part.start, "end_seconds": part.end, "status": status,
            "progress": progress, "progress_message": row.get("progress_message"),
            "clips_count": int(row.get("clips_count") or 0),
            "youtube_retry_at": row.get("youtube_retry_at") if status == "queued" else None,
        })
    statuses = {part["status"] for part in parts}
    if header["cancelled_at"]:
        status = "cancelled"
    elif statuses == {"completed"}:
        status = "completed"
    elif statuses & {"error", "failed", "cancelled", "deleted"}:
        status = "partially_failed" if statuses & {"completed", "queued", "processing"} else "failed"
    elif statuses == {"queued"}:
        status = "queued"
    else:
        status = "processing"
    waiting_for_batch = bool(header["waiting_for_batch"]) and status in {"queued", "processing"}
    return {
        **{key: header[key] for key in ("mode", "source_title", "source_duration_seconds", "total_parts", "created_at")},
        "batch_id": batch_id, "task_id": next((p["task_id"] for p in parts if p["task_id"]), None),
        "parts": parts, "status": status, "is_planning": bool(header["is_planning"]) and status in {"queued", "processing"},
        "waiting_for_batch": waiting_for_batch,
        # Kept for clients that predate the provider-neutral batch state.
        "waiting_for_gemini": waiting_for_batch,
        "progress": weighted_progress // sum(part.duration for part in planned),
    }


async def cancel_batch(db, user_id: str, batch_id: str) -> list[str]:
    """Cancel active siblings and refund them under the same transaction."""
    changed = await db.execute(text("""
        UPDATE task_batches b SET cancelled_at = now()
        WHERE b.id = :batch AND b.user_id = :user AND b.cancelled_at IS NULL
          AND EXISTS (SELECT 1 FROM tasks t WHERE t.batch_id = b.id AND t.status IN ('queued', 'processing'))
        RETURNING b.id
    """), {"user": user_id, "batch": batch_id})
    task_ids = []
    if changed.scalar_one_or_none():
        result = await db.execute(text("""
            UPDATE tasks SET status = 'cancelled', progress = 0, progress_message = 'Cancelled by user',
                updated_at = now() WHERE batch_id = :batch AND status IN ('queued', 'processing')
            RETURNING id
        """), {"batch": batch_id})
        task_ids = list(result.scalars())
        for task_id in task_ids:
            await refund_failed_minute_usage(db, task_id)
    await db.commit()
    return task_ids


async def dispatch_batch_parts(db, queue=JobQueue, *, batch_id=None, limit=40) -> int:
    """Retry undispatched queued parts after a Redis failure or API restart."""
    dispatched = 0
    for _ in range(limit):
        row = (await db.execute(text("""
            SELECT t.id, t.user_id, t.font_family, t.font_size, t.font_color, t.caption_template,
                   t.processing_mode, t.source_metadata, s.url, s.type
            FROM tasks t JOIN task_batches b ON b.id = t.batch_id JOIN sources s ON s.id = t.source_id
            WHERE t.status = 'queued' AND t.part_dispatched_at IS NULL AND b.cancelled_at IS NULL
              AND COALESCE(CAST(t.source_metadata->>'youtube_retry_at' AS timestamptz), now()) <= now()
              AND ((b.highlight_plan->>'ai_batch' IS NULL AND b.highlight_plan->>'gemini_batch' IS NULL)
                   OR COALESCE(LEAST(
                        CAST(b.highlight_plan->>'ai_batch_poll_at' AS timestamptz),
                        CAST(b.highlight_plan->>'gemini_batch_poll_at' AS timestamptz)
                      ), now()) <= now())
              AND (b.highlight_plan IS NULL OR b.highlight_plan ? 'segments' OR t.part_index = (
                  SELECT min(sibling.part_index) FROM tasks sibling WHERE sibling.batch_id = b.id
              ))
              AND (CAST(:batch AS VARCHAR) IS NULL OR t.batch_id = :batch)
            ORDER BY t.created_at, t.part_index LIMIT 1 FOR UPDATE OF t SKIP LOCKED
        """), {"batch": batch_id})).mappings().first()
        if row is None:
            await db.commit()
            break
        metadata = row["source_metadata"]
        args = (
            row["id"], row["url"], row["type"], row["user_id"], row["font_family"], row["font_size"],
            row["font_color"], row["caption_template"], row["processing_mode"], metadata["output_format"],
            metadata["add_subtitles"], new_task_cleanup_settings(metadata), metadata["clip_length"],
        )
        try:
            await queue.enqueue_processing_job(
                "process_video_task", row["processing_mode"], *args, _job_id=metadata["processing_job_id"],
            )
        except DuplicateJobError:
            pass
        except Exception as exc:
            await db.rollback()
            logger.warning("Batch dispatch will retry (%s)", type(exc).__name__)
            break
        await db.execute(text("""
            UPDATE tasks SET part_dispatched_at = now(), updated_at = now() WHERE id = :task
        """), {"task": row["id"]})
        await db.commit()
        dispatched += 1
    return dispatched


async def dispatch_source_batch_jobs(ctx):
    from ..database import AsyncSessionLocal
    from ..workers.video_admission import UPLOAD_WAIT_KEY

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text("""
            SELECT t.id, t.source_metadata->>'processing_job_id' AS job_id
            FROM tasks t JOIN task_batches b ON t.batch_id = b.id
            WHERE t.status IN ('queued', 'processing') AND b.cancelled_at IS NULL
              AND t.part_dispatched_at IS NOT NULL AND t.updated_at < now() - interval '2 minutes'
            ORDER BY t.part_dispatched_at LIMIT 100
        """))).mappings().all()
        redis = ctx["redis"]
        for row in rows:
            job_id = row["job_id"]
            if await redis.exists(job_key_prefix + job_id, in_progress_key_prefix + job_id,
                                  UPLOAD_WAIT_KEY.format(task_id=row["id"])):
                continue
            try:
                async with task_run_guard(db, row["id"]):
                    await db.execute(text("""
                        UPDATE tasks SET status = 'queued', part_dispatched_at = NULL, updated_at = now(),
                            source_metadata = source_metadata || jsonb_build_object('processing_job_id', CAST(:new AS TEXT))
                        WHERE id = :id AND status IN ('queued', 'processing')
                          AND source_metadata->>'processing_job_id' = :old
                    """), {"id": row["id"], "old": job_id, "new": f"{row['id']}:{secrets.token_hex(16)}"})
                    await db.commit()
            except TaskRunBusy:
                continue
        return await dispatch_batch_parts(db)
