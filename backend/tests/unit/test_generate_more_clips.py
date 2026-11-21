import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.ai import (
    AdditionalClipsEvaluation,
    TranscriptSegment,
    ViralityAnalysis,
    build_additional_clips_prompt,
    evaluate_additional_clips,
)


@pytest.fixture(autouse=True)
def fake_additional_clips_agent(monkeypatch):
    monkeypatch.setattr("src.ai.get_additional_clips_agent", lambda clip_length="auto": MagicMock())


def test_build_additional_clips_prompt_formats_clips_and_instructions():
    transcript = "[00:01 - 00:30] First thought here.\n[00:30 - 01:00] Second thought here."
    existing_clips = [
        {
            "start_time": "00:01",
            "end_time": "00:30",
            "hook_title": "First Thought",
            "text": "First thought here.",
        }
    ]

    prompt = build_additional_clips_prompt(
        transcript,
        existing_clips,
        source_duration_seconds=60,
        instructions="Focus on the second topic",
    )

    assert "Total Video Duration: 1m 0s" in prompt
    assert 'Clip 1: [00:01 - 00:30] "First Thought"' in prompt
    assert "Focus on the second topic" in prompt
    assert "First thought here." in prompt


@pytest.mark.asyncio
async def test_evaluate_additional_clips_empty_transcript():
    res = await evaluate_additional_clips("", [], 60)
    assert res.can_generate is False
    assert "no transcript" in res.reason.lower()
    assert res.segments == []


@pytest.mark.asyncio
async def test_evaluate_additional_clips_ai_says_no_more_clips():
    fake_output = AdditionalClipsEvaluation(
        can_generate=False,
        reason="All strong moments in this 60s video are already covered by existing clips.",
        segments=[],
    )

    with patch("src.ai._run_transcript_analysis", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = MagicMock(output=fake_output)
        res = await evaluate_additional_clips(
            "[00:01 - 00:30] Segment 1.\n[00:30 - 01:00] Segment 2.",
            [{"start_time": "00:01", "end_time": "00:30"}, {"start_time": "00:30", "end_time": "01:00"}],
            source_duration_seconds=60,
        )

        assert res.can_generate is False
        assert "All strong moments" in res.reason
        assert res.segments == []


@pytest.mark.asyncio
async def test_evaluate_additional_clips_filters_duplicate_overlap():
    fake_seg_dup = TranscriptSegment(
        start_time="00:05",
        end_time="00:28",
        text="Duplicate of clip 1.",
        hook_title="Duplicate Clip",
        virality=ViralityAnalysis(total_score=85),
    )
    fake_output = AdditionalClipsEvaluation(
        can_generate=True,
        reason="Found another clip candidate.",
        segments=[fake_seg_dup],
    )

    with patch("src.ai._run_transcript_analysis", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = MagicMock(output=fake_output)
        res = await evaluate_additional_clips(
            "[00:01 - 00:30] Segment 1.\n[00:30 - 01:00] Segment 2.",
            [{"start_time": "00:01", "end_time": "00:30"}],
            source_duration_seconds=60,
        )

        # Because fake_seg_dup heavily overlaps with [00:01 - 00:30], it gets filtered out
        assert res.can_generate is False
        assert res.segments == []


@pytest.mark.asyncio
async def test_evaluate_additional_clips_returns_new_segments():
    fake_seg_new = TranscriptSegment(
        start_time="00:31",
        end_time="00:58",
        text="Second thought here.",
        hook_title="Second Thought",
        virality=ViralityAnalysis(total_score=88),
    )
    fake_output = AdditionalClipsEvaluation(
        can_generate=True,
        reason="Found an untapped moment about the second thought.",
        segments=[fake_seg_new],
    )

    with patch("src.ai._run_transcript_analysis", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = MagicMock(output=fake_output)
        res = await evaluate_additional_clips(
            "[00:01 - 00:30] Segment 1.\n[00:31 - 00:58] Second thought here.",
            [{"start_time": "00:01", "end_time": "00:30"}],
            source_duration_seconds=60,
        )

        assert res.can_generate is True
        assert len(res.segments) == 1
        assert res.segments[0].hook_title == "Second Thought"
