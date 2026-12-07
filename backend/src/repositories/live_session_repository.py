"""Durable session ownership and window cursor operations for live capture."""

from sqlalchemy import text


async def claim_session(db, session_id: str, *, owner: str, lease_seconds: int) -> dict | None:
    """Claim an unowned/expired session and return its new fencing epoch."""
    result = await db.execute(text("""
        UPDATE live_sessions
        SET lease_owner = :owner, lease_epoch = lease_epoch + 1,
            lease_expires_at = now() + (:lease_seconds * interval '1 second'),
            heartbeat_at = now(), updated_at = now()
        WHERE id = :id AND capture_state IN ('queued','connecting','capturing','reconnecting','stopping')
          AND (lease_expires_at IS NULL OR lease_expires_at <= now() OR lease_owner = :owner)
        RETURNING id, lease_epoch, lease_expires_at, capture_state
    """), {"id": session_id, "owner": owner, "lease_seconds": lease_seconds})
    return result.mappings().first()


async def heartbeat(db, session_id: str, *, owner: str, epoch: int, lease_seconds: int) -> bool:
    result = await db.execute(text("""
        UPDATE live_sessions SET heartbeat_at = now(),
            lease_expires_at = now() + (:lease_seconds * interval '1 second'), updated_at = now()
        WHERE id = :id AND lease_owner = :owner AND lease_epoch = :epoch
          AND lease_expires_at > now() AND capture_state IN ('queued','connecting','capturing','reconnecting','stopping')
    """), {"id": session_id, "owner": owner, "epoch": epoch, "lease_seconds": lease_seconds})
    return result.rowcount == 1


async def reserve_window(db, session_id: str, *, owner: str, epoch: int, window_index: int) -> bool:
    result = await db.execute(text("""
        INSERT INTO live_windows(id, session_id, window_index, state)
        SELECT gen_random_uuid()::text, id, :window_index, 'reserved' FROM live_sessions
        WHERE id = :id AND lease_owner = :owner AND lease_epoch = :epoch AND lease_expires_at > now()
          AND stop_requested_at IS NULL AND capture_state IN ('connecting','capturing','reconnecting')
        ON CONFLICT (session_id, window_index) DO NOTHING
    """), {"id": session_id, "owner": owner, "epoch": epoch, "window_index": window_index})
    return result.rowcount == 1


async def seal_window(db, session_id: str, *, owner: str, epoch: int, window_index: int,
                      object_key: str, sha256: str, media_bytes: int,
                      duration_seconds: float, validation: str) -> bool:
    """Publish verified immutable media only while this producer still owns the lease."""
    result = await db.execute(text("""
        UPDATE live_windows w SET state = 'ready', media_object_key = :object_key,
            media_sha256 = :sha256, media_bytes = :media_bytes,
            measured_duration_seconds = :duration, validation = CAST(:validation AS jsonb), updated_at = now()
        FROM live_sessions s
        WHERE w.session_id = s.id AND s.id = :id AND w.window_index = :window_index
          AND w.state IN ('reserved','sealing') AND s.lease_owner = :owner
          AND s.lease_epoch = :epoch AND s.lease_expires_at > now()
    """), {"id": session_id, "owner": owner, "epoch": epoch, "window_index": window_index,
          "object_key": object_key, "sha256": sha256, "media_bytes": media_bytes,
          "duration": duration_seconds, "validation": validation})
    return result.rowcount == 1


async def advance_cursor(db, session_id: str, *, owner: str, epoch: int, cursor: str) -> bool:
    result = await db.execute(text("""
        UPDATE live_sessions SET cursor = CAST(:cursor AS jsonb), updated_at = now()
        WHERE id = :id AND lease_owner = :owner AND lease_epoch = :epoch AND lease_expires_at > now()
    """), {"id": session_id, "owner": owner, "epoch": epoch, "cursor": cursor})
    return result.rowcount == 1
