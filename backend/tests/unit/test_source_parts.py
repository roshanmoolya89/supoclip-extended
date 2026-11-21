import pytest
import shutil
import subprocess
from unittest.mock import AsyncMock

from src.clip_source_map import load_clip_source_ranges, save_clip_source_ranges
from src.media.ffmpeg import ffprobe_duration
from src.services import source_part_media
from src.services.source_part_media import materialize_source_part, materialize_youtube_part_highlights
from src.source_parts import SourcePart, offset_clip_segment, parse_source_selection, plan_source_parts, verified_part_end
from src.youtube_proxy import ByteBudget
from src.youtube_source import TimeMap, TimeSpan, build_time_map, load_time_map, restore_clip_timeline, save_time_map


@pytest.mark.parametrize("size,count", [(3600, 8), (5400, 6)])
def test_full_split_covers_the_recording(size, count):
    selection = parse_source_selection({"mode": "split_full_source", "part_size_seconds": size})
    parts = plan_source_parts(selection, 28800, 5400)
    assert len(parts) == count
    assert parts[0].start == 0
    assert parts[-1].end == 28800
    assert all(left.end == right.start for left, right in zip(parts, parts[1:]))
    assert sum(part.duration for part in parts) == 28800


def test_range_disallows_mixed_modes_bool_and_out_of_bounds():
    with pytest.raises(ValueError):
        parse_source_selection({"mode": "single_range", "range_start_seconds": False, "range_end_seconds": 60})
    with pytest.raises(ValueError):
        parse_source_selection({"mode": "split_full_source", "part_size_seconds": 5400, "range_start_seconds": 0})
    selection = parse_source_selection({"mode": "single_range", "range_start_seconds": 3600, "range_end_seconds": 9001})
    with pytest.raises(ValueError):
        plan_source_parts(selection, 28800, 5400)


def test_offsets_shift_source_timestamps_and_keep_render_offsets():
    segment = {"start_time": "00:04", "end_time": "00:32", "source_ranges": [[4, 32]], "output_start": 0}
    absolute = offset_clip_segment(segment, 5400)
    assert absolute == {"start_time": "90:04", "end_time": "90:32", "source_ranges": [(5404, 5432)], "output_start": 0}
    assert segment["source_ranges"] == [[4, 32]]
    assert verified_part_end(SourcePart(5400, 7200), 7200, 7199.2) == 7199.2
    with pytest.raises(ValueError, match="duration changed"):
        verified_part_end(SourcePart(5400, 7200), 7200, 7100)


@pytest.mark.asyncio
async def test_youtube_highlight_fetch_offsets_to_source_and_saves_part_timeline(tmp_path, monkeypatch):
    fetched = tmp_path / "download.mp4"
    fetched.write_bytes(b"media")
    save_time_map(fetched, build_time_map([(14406, 14426)]))
    workspace = tmp_path / "part"
    workspace.mkdir()
    budget = ByteBudget(1000)

    def download(_url, _id, segments, **kwargs):
        assert segments == [{"start_time": "240:06", "end_time": "240:26"}]
        assert kwargs["budget"] is budget
        return fetched

    monkeypatch.setattr(source_part_media, "materialize_clip_source", download)
    render = await materialize_youtube_part_highlights(
        "https://youtu.be/AbCdEfG1234", SourcePart(14400, 14500), "task-a", workspace,
        budget, 27000, None, [{"start_time": "00:06", "end_time": "00:26"}],
    )

    assert render.parent == workspace
    assert load_time_map(render) == build_time_map([(6, 26)])


@pytest.mark.asyncio
@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is required")
async def test_materialized_upload_has_local_media_and_absolute_clip_ranges(tmp_path):
    original = tmp_path / "original.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=96x96:d=2",
        "-f", "lavfi", "-i", "color=c=blue:s=96x96:d=2",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0", "-c:v", "libx264", str(original),
    ], check=True)
    service = AsyncMock()
    service.resolve_stored_upload.return_value = original
    output = await materialize_source_part(
        service, {"source_duration_seconds": 4}, SourcePart(2, 4), "upload://example.mp4", "video_url",
        "task-a", tmp_path, None, None, None,
    )
    assert ffprobe_duration(output) == pytest.approx(2.0, abs=0.1)
    first_pixel = subprocess.run([
        "ffmpeg", "-v", "error", "-i", str(output), "-vf", "scale=1:1", "-frames:v", "1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ], check=True, capture_output=True).stdout
    assert first_pixel[0] < 20 and first_pixel[2] > 230

    save_clip_source_ranges(output, [(0.5, 1.5)], [0])
    info = restore_clip_timeline(
        {"path": str(output)}, TimeMap((TimeSpan(2, 4, 0),)), {"start_time": "00:02", "end_time": "00:04"},
    )
    assert info["start_time"] == "00:02"
    assert load_clip_source_ranges(output) == [(2.5, 3.5)]
