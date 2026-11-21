"""Validated, half-open source ranges used by admission and rendering."""

import math
from dataclasses import dataclass


PART_SIZES = (3600, 5400)
SOURCE_DURATION_TOLERANCE = 2.0


@dataclass(frozen=True)
class SourcePart:
    start: int
    end: int

    @property
    def duration(self) -> int:
        return self.end - self.start


def parse_source_selection(value: object) -> dict[str, int | str]:
    if isinstance(value, dict):
        fields = {
            "single_range": {"range_start_seconds", "range_end_seconds"},
            "split_full_source": {"part_size_seconds"},
        }.get(value.get("mode") if isinstance(value.get("mode"), str) else "")
        if fields is not None and value.keys() == fields | {"mode"}:
            if all(type(value[field]) is int and value[field] >= 0 for field in fields):
                return value
    raise ValueError("Choose one valid source range or a supported part size in whole seconds.")


def available_part_sizes(part_limit: int) -> list[int]:
    return [size for size in PART_SIZES if size <= part_limit]


def plan_source_parts(selection: dict, duration: float, part_limit: int) -> list[SourcePart]:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("The source duration could not be verified.")
    duration_seconds = math.ceil(duration)
    if selection["mode"] == "single_range":
        start, end = selection["range_start_seconds"], selection["range_end_seconds"]
        if not 0 <= start < end <= duration_seconds or end - start > part_limit:
            raise ValueError("The range must be within the source and at most the part limit.")
        return [SourcePart(start, end)]

    size = selection["part_size_seconds"]
    if size not in available_part_sizes(part_limit):
        raise ValueError("This part size exceeds the configured limit or is unsupported.")
    return [SourcePart(start, min(start + size, duration_seconds)) for start in range(0, duration_seconds, size)]


def verified_part_end(part: SourcePart, expected_duration: int, actual_duration: float) -> float:
    if (
        not math.isfinite(actual_duration)
        or abs(actual_duration - expected_duration) > SOURCE_DURATION_TOLERANCE
        or actual_duration <= part.start
    ):
        raise ValueError("The source duration changed. Check the video and submit it again.")
    return min(part.end, actual_duration)


def offset_clip_segment(segment: dict, offset: int) -> dict:
    """Move stored source times while leaving clip-local playback positions alone."""
    from .media.timeline import seconds_to_mmss
    from .youtube_source import parse_clock

    absolute = dict(segment)
    for key in ("start_time", "end_time", "hook_start_time", "hook_end_time"):
        clock = parse_clock(segment.get(key))
        if clock is not None:
            absolute[key] = seconds_to_mmss(clock + offset)
    for key in ("source_ranges", "keep_ranges"):
        if segment.get(key):
            absolute[key] = [(start + offset, end + offset) for start, end in segment[key]]
    return absolute


def offset_workflow_ranges(value, offset: int):
    """Translate source ranges nested in a display plan, preserving output offsets."""
    if isinstance(value, list):
        return [offset_workflow_ranges(item, offset) for item in value]
    if isinstance(value, dict):
        return {
            key: [[a + offset, b + offset] for a, b in item]
            if key in {"ranges", "source_ranges", "keep_ranges"} and isinstance(item, list)
            and all(isinstance(pair, (list, tuple)) and len(pair) == 2
                    and all(isinstance(seconds, (int, float)) for seconds in pair) for pair in item)
            else offset_workflow_ranges(item, offset)
            for key, item in value.items()
        }
    return value
