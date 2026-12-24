"""Stream every clip of a task as one ZIP, without staging it on disk.

The archive is produced on the fly: each clip is read in chunks from local
disk or object storage, written through ``zipfile`` into an in-memory sink, and
the sink is drained after every chunk. Memory stays at about one chunk per
download and nothing is written to disk.

Entries use DEFLATE at level 0 (stored blocks, no compression work; MP4 is
already compressed). Because the output is not seekable, sizes and CRCs go in
data descriptors after each entry. Readers that unpack a ZIP front to back
(Java's ``ZipInputStream``, some archive utilities) cannot find the end of a
STORED entry that has a data descriptor, but they can for a DEFLATE stream,
so this keeps streamed archives readable everywhere for ~0.01% overhead.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import json
import logging
from pathlib import Path
import re
import secrets
import time
from typing import Any, AsyncIterator, Callable, Iterable
from urllib.parse import quote
import unicodedata
import zipfile

import redis.asyncio as redis

from .config import get_config
from .media_storage import MediaStorage, is_s3
from .utils.async_helpers import run_in_thread

logger = logging.getLogger(__name__)

CHUNK_BYTES = 1024 * 1024
# zipfile switches to ZIP64 records at 2 GiB less a margin; force them early
# for entries that could cross the limit.
ZIP64_THRESHOLD = int(zipfile.ZIP64_LIMIT / 1.05)
SLUG_MAX_CHARS = 60


@dataclass(frozen=True)
class ArchiveEntry:
    name: str
    reference: str
    size: int
    content: bytes | None = None


class ClipArchiveBusy(Exception):
    pass


def slugify(text: str | None, max_chars: int = SLUG_MAX_CHARS) -> str:
    """Lowercase, filesystem-safe slug that keeps non-Latin letters."""
    normalized = unicodedata.normalize("NFKC", text or "").casefold()
    slug = re.sub(r"[^\w]+", "-", normalized).replace("_", "-")
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    return slug[:max_chars].rstrip("-")


def archive_entry_names(clips: list[dict[str, Any]]) -> list[str]:
    """``01-hook-title.mp4`` in the given order.

    The position prefix keeps names unique even when hook titles repeat.
    """
    width = max(2, len(str(len(clips))))
    names = []
    for position, clip in enumerate(clips, start=1):
        label = slugify(clip.get("hook_title")) or f"clip-{slugify(str(clip.get('id', '')))[:8] or position}"
        names.append(f"{position:0{width}d}-{label}.mp4")
    return names


# "Part 3: Title" / "Teil 3 – Title": the label the series pipeline prefixes
# onto a part's hook title (same pattern as the task page's partTitle).
_PART_PREFIX_RE = re.compile(r"^\s*\S{0,12}?\s*(\d+)\s*\S{0,3}?\s*[:：–—\-·|]\s*")
# Characters Windows, macOS or common unzip tools refuse in a file name.
_UNSAFE_NAME_CHARS_RE = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]+')
PART_TITLE_MAX_CHARS = 80


def _part_title(clip: dict[str, Any]) -> str:
    """A part's own title: the planned title, else its hook title without "Part n:"."""
    meta = clip.get("workflow_meta") or {}
    title = (meta.get("title") or "").strip() if isinstance(meta, dict) else ""
    if not title:
        title = (clip.get("hook_title") or "").strip()
        match = _PART_PREFIX_RE.match(title)
        if match and int(match.group(1)) == clip.get("part_number"):
            title = title[match.end():]
    title = unicodedata.normalize("NFKC", title)
    title = re.sub(r"\s+", " ", _UNSAFE_NAME_CHARS_RE.sub(" ", title)).strip()
    if len(title) > PART_TITLE_MAX_CHARS:
        title = title[:PART_TITLE_MAX_CHARS].rsplit(" ", 1)[0] or title[:PART_TITLE_MAX_CHARS]
    # A name may not end in a dot or space on Windows.
    return title.rstrip(". ")


def _part_order(clip: dict[str, Any]) -> tuple[bool, int]:
    number = clip.get("part_number")
    return (not isinstance(number, int), number if isinstance(number, int) else 0)


def order_for_archive(clips: list[dict[str, Any]], workflow: str | None) -> list[dict[str, Any]]:
    """Clips in the order they are meant to be watched.

    A series plays by part number (a split part's halves stay together in
    clip order); everything else keeps clip order.
    """
    if workflow != "series":
        return list(clips)
    return sorted(clips, key=_part_order)


def series_entry_names(clips: list[dict[str, Any]]) -> list[str]:
    """``Part 01 - Title.mp4`` for clips already in part order.

    Names carry the part's own number, so a part whose file is missing leaves
    a gap instead of renumbering the rest. The halves of a split part become
    ``Part 03.1`` and ``Part 03.2``. A clip without a part number (none is
    expected) is named ``Clip NN`` by its position.
    """
    numbers = [clip.get("part_number") for clip in clips]
    known = [number for number in numbers if isinstance(number, int)]
    width = max(2, len(str(max(known, default=0))), len(str(len(clips))))
    halves = {number: known.count(number) for number in known}
    seen: dict[int, int] = {}
    names = []
    for position, (clip, number) in enumerate(zip(clips, numbers), start=1):
        if isinstance(number, int):
            label = f"Part {number:0{width}d}"
            if halves[number] > 1:
                seen[number] = seen.get(number, 0) + 1
                label = f"{label}.{seen[number]}"
        else:
            label = f"Clip {position:0{width}d}"
        title = _part_title(clip)
        names.append(f"{label} - {title}.mp4" if title else f"{label}.mp4")
    return names


def archive_filename(title: str | None) -> str:
    return f"{slugify(title) or 'supoclip'}-clips.zip"


def transcript_archive_filename(title: str | None) -> str:
    return f"{slugify(title) or 'supoclip'}-transcripts.zip"


def campaign_archive_filename(title: str | None) -> str:
    return f"{slugify(title) or 'supoclip'}-campaign-package.zip"


def format_platform_caption_text(item: dict[str, Any]) -> str:
    """Format single platform copy into a ready-to-copy text file."""
    parts = []
    title = (item.get("title") or "").strip()
    if title:
        parts.append(f"Title: {title}\n")
    caption = (item.get("caption") or "").strip()
    if caption:
        parts.append(caption)
    hashtags = item.get("hashtags")
    if isinstance(hashtags, list) and hashtags:
        tags_str = " ".join(f"#{t.lstrip('#')}" for t in hashtags)
        parts.append(f"\n{tags_str}")
    elif isinstance(hashtags, str) and hashtags.strip():
        parts.append(f"\n{hashtags.strip()}")
    mentions = item.get("mentions")
    if isinstance(mentions, list) and mentions:
        mentions_str = " ".join(f"@{m.lstrip('@')}" for m in mentions)
        parts.append(f"\nMentions: {mentions_str}")
    return "\n".join(parts).strip() + "\n"


def format_clip_captions_text(
    social_items: list[dict[str, Any]],
    clip: dict[str, Any],
) -> str:
    """Format human-readable combined captions document for all platforms."""
    lines = [
        "=" * 70,
        f"Clip: {clip.get('hook_title') or clip.get('id') or 'Clip'}",
        f"ID: {clip.get('id')}",
        "=" * 70,
        "",
    ]
    if not social_items:
        lines.append("No campaign social content has been generated for this clip yet.")
        lines.append("")
        transcript = (clip.get("text") or "").strip()
        if transcript:
            lines.append("Transcript:")
            lines.append(transcript)
            lines.append("")
        return "\n".join(lines)

    for item in social_items:
        provider = str(item.get("provider") or "generic").upper()
        lines.append(f"--- [{provider}] ---")
        title = (item.get("title") or "").strip()
        if title:
            lines.append(f"Title: {title}")
        caption = (item.get("caption") or "").strip()
        if caption:
            lines.append("Caption:")
            lines.append(caption)
        hashtags = item.get("hashtags")
        if isinstance(hashtags, list) and hashtags:
            clean_tags = " ".join(f"#{t.lstrip('#')}" for t in hashtags)
            lines.append(f"Hashtags: {clean_tags}")
        elif isinstance(hashtags, str) and hashtags.strip():
            lines.append(f"Hashtags: {hashtags.strip()}")
        mentions = item.get("mentions")
        if isinstance(mentions, list) and mentions:
            clean_mentions = " ".join(f"@{m.lstrip('@')}" for m in mentions)
            lines.append(f"Mentions: {clean_mentions}")
        unresolved = item.get("unresolved")
        if isinstance(unresolved, list) and unresolved:
            lines.append(f"Warning: Unresolved mentions: {', '.join(unresolved)}")
        if item.get("stale"):
            lines.append("Note: Content may be stale relative to the latest transcript/rules.")
        lines.append("")

    return "\n".join(lines)


EXPORT_STRUCTURES = ("nested", "grouped", "flat")


def format_clip_hashtags_text(
    social_items: list[dict[str, Any]],
    clip: dict[str, Any],
) -> str:
    """Format a dedicated hashtag sheet with per-platform tags and a combined copy-paste line."""
    lines = [
        "=" * 70,
        f"Hashtags: {clip.get('hook_title') or clip.get('id') or 'Clip'}",
        "=" * 70,
        "",
    ]
    all_tags: list[str] = []
    seen: set[str] = set()
    any_found = False

    for item in social_items:
        provider = str(item.get("provider") or "generic").upper()
        raw = item.get("hashtags")
        tags: list[str] = []
        if isinstance(raw, list):
            tags = [f"#{str(t).strip().lstrip('#')}" for t in raw if str(t).strip().lstrip("#")]
        elif isinstance(raw, str) and raw.strip():
            tags = [
                f"#{tok.lstrip('#')}"
                for tok in re.split(r"[\s,]+", raw.strip())
                if tok.lstrip("#")
            ]
        if tags:
            any_found = True
            lines.append(f"[{provider}]")
            lines.append(" ".join(tags))
            lines.append("")
            for tag in tags:
                key = tag.casefold()
                if key not in seen:
                    seen.add(key)
                    all_tags.append(tag)

    if any_found:
        lines.append("[ALL UNIQUE HASHTAGS]")
        lines.append(" ".join(all_tags))
        lines.append("")
    else:
        lines.append("No hashtags have been generated for this clip yet.")
        lines.append("")

    return "\n".join(lines)


def format_brief_and_rules_text(
    task: dict[str, Any] | None = None,
    campaign: dict[str, Any] | None = None,
) -> str:
    """Format the original brief, campaign rules, platform overrides, and task instructions."""
    task = task or {}
    task_title = task.get("source_title") or task.get("title") or "SupoClip Task"
    lines = [
        "=" * 80,
        "Original Brief & Campaign Rules",
        "=" * 80,
        f"Source Video: {task_title}",
    ]
    source_url = (task.get("source_url") or "").strip()
    if source_url:
        lines.append(f"Source URL: {source_url}")
    workflow_options = task.get("workflow_options") if isinstance(task.get("workflow_options"), dict) else {}
    video_instructions = (workflow_options.get("instructions") or "").strip()
    if video_instructions:
        lines.extend(["", "Video Instructions:", video_instructions])

    if not campaign:
        lines.extend([
            "",
            "Campaign: None attached to this export.",
            "=" * 80,
        ])
        return "\n".join(lines) + "\n"

    lines.extend([
        "",
        f"Campaign: {campaign.get('name') or 'Untitled Campaign'}",
    ])
    platforms = campaign.get("platforms")
    if isinstance(platforms, list) and platforms:
        lines.append(f"Platforms: {', '.join(str(p) for p in platforms)}")

    description = (campaign.get("description") or "").strip()
    if description:
        lines.extend(["", "Original Brief / Description:", description])

    rules = campaign.get("rules") if isinstance(campaign.get("rules"), dict) else {}
    if rules:
        lines.extend(["", "Campaign Rules:"])
        simple_fields = [
            ("Tone", rules.get("tone")),
            ("Caption Structure", rules.get("caption_structure")),
            ("Title Rules", rules.get("title_rules")),
            ("Credits Line", rules.get("credits_line")),
            ("Mention Policy", rules.get("mention_policy")),
            ("Topics to Avoid", rules.get("topics_to_avoid")),
        ]
        for label, value in simple_fields:
            if isinstance(value, str) and value.strip():
                lines.append(f"  - {label}: {value.strip()}")

        hashtag_rules = rules.get("hashtag_rules")
        if isinstance(hashtag_rules, dict) and hashtag_rules:
            lines.append("  - Hashtag Rules:")
            req = hashtag_rules.get("required")
            if isinstance(req, list) and req:
                lines.append(f"      Required: {' '.join('#' + str(t).lstrip('#') for t in req)}")
            opt = hashtag_rules.get("optional")
            if isinstance(opt, list) and opt:
                lines.append(f"      Optional: {' '.join('#' + str(t).lstrip('#') for t in opt)}")
            max_count = hashtag_rules.get("max_count")
            if max_count is not None:
                lines.append(f"      Max Count: {max_count}")

        video_rules = rules.get("video_rules")
        if isinstance(video_rules, dict) and video_rules:
            lines.append("  - Video Rules:")
            for k, label in (
                ("output_format", "Format"),
                ("clip_length", "Clip Length"),
                ("instructions", "Instructions"),
                ("creator_overlay", "Creator Overlay"),
            ):
                val = video_rules.get(k)
                if isinstance(val, str) and val.strip():
                    lines.append(f"      {label}: {val.strip()}")

        subtitle_rules = rules.get("subtitle_rules")
        if isinstance(subtitle_rules, dict) and subtitle_rules:
            lines.append("  - Subtitle Rules:")
            for k, label in (
                ("caption_template", "Template"),
                ("font_family", "Font"),
                ("font_size", "Size"),
                ("font_color", "Color"),
            ):
                val = subtitle_rules.get(k)
                if val not in (None, ""):
                    lines.append(f"      {label}: {val}")

    overrides = campaign.get("platform_overrides") if isinstance(campaign.get("platform_overrides"), dict) else {}
    if overrides:
        lines.extend(["", "Platform Overrides:"])
        for platform, cfg in overrides.items():
            if not isinstance(cfg, dict) or not cfg:
                continue
            lines.append(f"  [{str(platform).upper()}]")
            for k, label in (
                ("caption_structure", "Caption Structure"),
                ("title_rules", "Title Rules"),
                ("credits_line", "Credits Line"),
                ("mention_policy", "Mention Policy"),
            ):
                val = cfg.get(k)
                if isinstance(val, str) and val.strip():
                    lines.append(f"    - {label}: {val.strip()}")
            tags = cfg.get("hashtags")
            if isinstance(tags, list) and tags:
                lines.append(f"    - Hashtags: {' '.join('#' + str(t).lstrip('#') for t in tags)}")

    lines.extend(["", "=" * 80])
    return "\n".join(lines) + "\n"


def resolve_campaign_export_entries(
    clips: list[dict[str, Any]],
    social_content_by_clip: dict[str, list[dict[str, Any]]],
    storage: MediaStorage,
    workflow: str | None = None,
    task: dict[str, Any] | None = None,
    campaign: dict[str, Any] | None = None,
    structure: str | None = None,
    folder_name: str | None = None,
) -> list[ArchiveEntry]:
    """Assemble all video clips, caption texts, hashtags, brief/rules, and metadata into archive entries."""
    if structure is not None and structure not in EXPORT_STRUCTURES:
        raise ValueError(f"Unsupported export structure: {structure}")

    present = []
    for clip in order_for_archive(clips, workflow):
        reference = clip.get("file_path") or ""
        if not reference:
            continue
        if is_s3(reference):
            size = storage.object_size(reference)
        else:
            path = Path(reference)
            size = path.stat().st_size if path.is_file() else None
        if size is None:
            logger.warning("Skipping clip %s in campaign archive: file is missing", clip.get("id"))
            continue
        present.append((clip, reference, size))

    kept = [clip for clip, _, _ in present]
    names = series_entry_names(kept) if workflow == "series" else archive_entry_names(kept)

    entries: list[ArchiveEntry] = []

    task_title = (task or {}).get("source_title") or (task or {}).get("title") or "SupoClip Task"
    campaign_name = (campaign or {}).get("name")
    root_prefix = ""
    if structure is not None:
        safe_root = slugify(folder_name) if folder_name else slugify(task_title)
        root_prefix = f"{safe_root or 'supoclip-export'}/"

    def _root(name: str) -> str:
        return f"{root_prefix}{name}"

    def _clip_video_path(clip_folder: str, video_name: str) -> str:
        if structure == "grouped":
            return _root(f"videos/{video_name}")
        if structure == "flat":
            return _root(video_name)
        return _root(f"{clip_folder}/{video_name}")

    def _clip_doc_path(clip_folder: str, doc_name: str) -> str:
        if structure == "grouped":
            return _root(f"docs/{clip_folder}-{doc_name}")
        if structure == "flat":
            return _root(f"{clip_folder}-{doc_name}")
        return _root(f"{clip_folder}/{doc_name}")

    # 1. Root summary README.txt
    readme_lines = [
        "=" * 80,
        "SupoClip Campaign Assets Package",
        "=" * 80,
        f"Source Video: {task_title}",
    ]
    if campaign_name:
        readme_lines.append(f"Campaign: {campaign_name}")
    if structure is not None:
        readme_lines.append(f"Folder Structure: {structure}")
    readme_lines.extend([
        f"Clips Exported: {len(kept)}",
        f"Exported Date: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}",
        "",
        "Folder Contents:",
    ])
    if structure is not None:
        readme_lines.append("  - brief-and-rules.txt: Original video instructions, campaign brief, and rules")
    readme_lines.extend([
        "  - Each clip includes:",
        "      * Full rendered video file (.mp4)",
        "      * captions.txt: Complete platform-by-platform copy, hashtags, and mentions",
    ])
    if structure is not None:
        readme_lines.append("      * hashtags.txt: Dedicated hashtag sheet for easy copy-paste")
    readme_lines.extend([
        "      * <platform>.txt: Clean text ready to copy-paste for that specific platform",
        "      * metadata.json: Structured JSON data for automation, schedulers, or APIs",
        "      * transcript.txt: Plaintext clip transcript (if available)",
        "=" * 80,
    ])
    readme_bytes = "\n".join(readme_lines).encode("utf-8")
    entries.append(ArchiveEntry(_root("README.txt"), "", len(readme_bytes), content=readme_bytes))

    # 1b. Root brief-and-rules.txt (structured exports)
    if structure is not None:
        brief_bytes = format_brief_and_rules_text(task=task, campaign=campaign).encode("utf-8")
        entries.append(
            ArchiveEntry(_root("brief-and-rules.txt"), "", len(brief_bytes), content=brief_bytes)
        )

    # 2. Root summary campaign-overview.json
    overview_data = {
        "task_id": (task or {}).get("id"),
        "source_title": task_title,
        "structure": structure or "legacy",
        "campaign": {
            "id": (campaign or {}).get("id"),
            "name": campaign_name,
            "description": (campaign or {}).get("description"),
            "platforms": (campaign or {}).get("platforms"),
            "rules": (campaign or {}).get("rules") if structure is not None else None,
        } if campaign else None,
        "clip_count": len(kept),
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "clips": [],
    }

    # 3. Process each clip
    for (clip, reference, size), video_name in zip(present, names):
        folder_name_clip = video_name[:-4]  # e.g. "01-why-sleep-matters"
        clip_id = str(clip.get("id") or "")
        social_items = social_content_by_clip.get(clip_id, [])

        entries.append(ArchiveEntry(_clip_video_path(folder_name_clip, video_name), reference, size))

        b_captions = format_clip_captions_text(social_items, clip).encode("utf-8")
        entries.append(
            ArchiveEntry(_clip_doc_path(folder_name_clip, "captions.txt"), "", len(b_captions), content=b_captions)
        )

        if structure is not None:
            b_hashtags = format_clip_hashtags_text(social_items, clip).encode("utf-8")
            entries.append(
                ArchiveEntry(_clip_doc_path(folder_name_clip, "hashtags.txt"), "", len(b_hashtags), content=b_hashtags)
            )

        for item in social_items:
            provider = str(item.get("provider") or "generic").lower()
            b_plat = format_platform_caption_text(item).encode("utf-8")
            entries.append(
                ArchiveEntry(_clip_doc_path(folder_name_clip, f"{provider}.txt"), "", len(b_plat), content=b_plat)
            )

        if social_items:
            b_json = json.dumps(social_items, indent=2, default=str).encode("utf-8")
            entries.append(
                ArchiveEntry(_clip_doc_path(folder_name_clip, "metadata.json"), "", len(b_json), content=b_json)
            )

        transcript = (clip.get("text") or "").strip()
        if transcript:
            b_trans = transcript.encode("utf-8")
            entries.append(
                ArchiveEntry(_clip_doc_path(folder_name_clip, "transcript.txt"), "", len(b_trans), content=b_trans)
            )

        overview_data["clips"].append({
            "id": clip_id,
            "folder": folder_name_clip,
            "video_file": video_name,
            "hook_title": clip.get("hook_title"),
            "platforms": [it.get("provider") for it in social_items if it.get("provider")],
        })

    b_overview = json.dumps(overview_data, indent=2, default=str).encode("utf-8")
    entries.append(
        ArchiveEntry(_root("campaign-overview.json"), "", len(b_overview), content=b_overview)
    )

    return entries


def resolve_transcript_entries(
    clips: list[dict[str, Any]], workflow: str | None = None
) -> list[ArchiveEntry]:
    """Build text archive entries using the same ordered clip naming as video ZIPs."""
    ordered = order_for_archive(clips, workflow)
    named = series_entry_names(ordered) if workflow == "series" else archive_entry_names(ordered)
    entries = []
    for clip, video_name in zip(ordered, named):
        transcript = clip.get("text")
        if not isinstance(transcript, str) or not transcript.strip():
            continue
        entries.append(ArchiveEntry(video_name[:-4] + ".txt", transcript, len(transcript.encode("utf-8"))))
    return entries


def open_transcript_entry(entry: ArchiveEntry):
    return io.BytesIO(entry.reference.encode("utf-8"))


def content_disposition(filename: str) -> str:
    """Attachment header with an ASCII fallback and an RFC 5987 UTF-8 name."""
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "-", ascii_name)
    ascii_name = re.sub(r"-{2,}", "-", ascii_name).strip("-.") or "supoclip-clips.zip"
    if not ascii_name.endswith(".zip"):
        ascii_name = "supoclip-clips.zip"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


def resolve_entries(
    clips: list[dict[str, Any]], storage: MediaStorage, workflow: str | None = None
) -> list[ArchiveEntry]:
    """Keep only clips whose file exists, with their size, in watch order. Blocking."""
    present = []
    for clip in order_for_archive(clips, workflow):
        reference = clip.get("file_path") or ""
        if not reference:
            continue
        if is_s3(reference):
            size = storage.object_size(reference)
        else:
            path = Path(reference)
            size = path.stat().st_size if path.is_file() else None
        if size is None:
            logger.warning("Skipping clip %s in archive: file is missing", clip.get("id"))
            continue
        present.append((clip, reference, size))
    kept = [clip for clip, _, _ in present]
    names = series_entry_names(kept) if workflow == "series" else archive_entry_names(kept)
    return [ArchiveEntry(name, reference, size) for name, (_, reference, size) in zip(names, present)]


def open_entry(entry: ArchiveEntry, storage: MediaStorage):
    """A binary reader with ``read(n)`` and ``close()``. Blocking."""
    if entry.content is not None:
        return io.BytesIO(entry.content)
    if is_s3(entry.reference):
        return storage.open_object(entry.reference)
    return open(entry.reference, "rb")


class _ChunkSink:
    """Write-only, non-seekable target that hands written bytes back out."""

    def __init__(self):
        self._chunks: list[bytes] = []
        self._offset = 0

    def write(self, data) -> int:
        data = bytes(data)
        self._chunks.append(data)
        self._offset += len(data)
        return len(data)

    def tell(self) -> int:
        return self._offset

    def seek(self, *_args):
        raise io.UnsupportedOperation("seek")

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        data = b"".join(self._chunks)
        self._chunks.clear()
        return data


def _entry_info(name: str) -> zipfile.ZipInfo:
    # ZipFile.open(name) would date entries 1980-01-01 and leave no permissions.
    info = zipfile.ZipInfo(name, date_time=time.localtime()[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    info._compresslevel = 0
    info.external_attr = 0o644 << 16
    return info


def _copy_chunk(source, target, size: int) -> bool:
    data = source.read(size)
    if not data:
        return False
    target.write(data)
    return True


async def stream_archive(
    entries: Iterable[ArchiveEntry],
    opener: Callable[[ArchiveEntry], Any],
    *,
    chunk_bytes: int = CHUNK_BYTES,
    on_chunk: Callable[[], Any] | None = None,
) -> AsyncIterator[bytes]:
    """Yield the ZIP's bytes. Blocking reads and writes run off the event loop.

    A read error mid-stream propagates, so the HTTP response is cut off and the
    browser reports a failed download instead of saving a truncated archive.
    """
    sink = _ChunkSink()
    archive = zipfile.ZipFile(sink, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=0, allowZip64=True)
    for entry in entries:
        source = await run_in_thread(opener, entry)
        try:
            target = archive.open(_entry_info(entry.name), mode="w", force_zip64=entry.size >= ZIP64_THRESHOLD)
            while await run_in_thread(_copy_chunk, source, target, chunk_bytes):
                data = sink.take()
                if data:
                    yield data
                if on_chunk is not None:
                    await on_chunk()
            await run_in_thread(target.close)
        finally:
            # Closing a file or an S3 body does not block; keep it synchronous
            # so it also runs when the client disconnects mid-download.
            source.close()
        data = sink.take()
        if data:
            yield data
    archive.close()
    data = sink.take()
    if data:
        yield data


# --- One archive download at a time per user --------------------------------
#
# Uvicorn may run several API processes or replicas, so the guard lives in
# Redis rather than in process memory. The key carries a random token and a
# short TTL that the stream refreshes while it is sending; a crashed process
# frees its slot within the TTL.

SLOT_TTL_MS = 60_000
SLOT_REFRESH_SECONDS = 15
_RELEASE = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) end return 0"
_REFRESH = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('pexpire', KEYS[1], ARGV[2]) end return 0"


def _slot_key(user_id: str) -> str:
    return f"clip_archive:{user_id}"


def _redis_client():
    config = get_config()
    return redis.Redis(
        host=config.redis_host, port=config.redis_port,
        password=config.redis_password, decode_responses=True,
    )


async def archive_in_progress(user_id: str) -> bool:
    client = _redis_client()
    try:
        return bool(await client.exists(_slot_key(user_id)))
    except Exception as exc:
        logger.warning("Could not check the clip archive slot: %s", exc)
        return False
    finally:
        await client.aclose()


class ArchiveSlot:
    """Held for the lifetime of one streamed archive."""

    def __init__(self, user_id: str):
        self.key = _slot_key(user_id)
        self.token = secrets.token_hex(16)
        self.client = None
        self._refreshed_at = 0.0

    async def acquire(self) -> "ArchiveSlot":
        client = _redis_client()
        try:
            acquired = await client.set(self.key, self.token, nx=True, px=SLOT_TTL_MS)
        except Exception as exc:
            # Fail open: a Redis outage should not block reading one's own clips.
            logger.warning("Could not reserve the clip archive slot: %s", exc)
            await client.aclose()
            return self
        if not acquired:
            await client.aclose()
            raise ClipArchiveBusy("A ZIP download of your clips is already in progress. Wait for it to finish, then try again.")
        self.client = client
        self._refreshed_at = time.monotonic()
        return self

    async def refresh(self) -> None:
        if self.client is None or time.monotonic() - self._refreshed_at < SLOT_REFRESH_SECONDS:
            return
        self._refreshed_at = time.monotonic()
        try:
            await self.client.eval(_REFRESH, 1, self.key, self.token, SLOT_TTL_MS)
        except Exception as exc:
            logger.warning("Could not refresh the clip archive slot: %s", exc)

    async def release(self) -> None:
        client, self.client = self.client, None
        if client is None:
            return
        try:
            await client.eval(_RELEASE, 1, self.key, self.token)
        except Exception as exc:
            logger.warning("Could not release the clip archive slot: %s", exc)
        finally:
            await client.aclose()


async def stream_with_slot(
    entries: list[ArchiveEntry], storage: MediaStorage, slot: ArchiveSlot
) -> AsyncIterator[bytes]:
    try:
        async for chunk in stream_archive(entries, lambda entry: open_entry(entry, storage), on_chunk=slot.refresh):
            yield chunk
    except Exception:
        logger.exception("Clip archive stream failed")
        raise
    finally:
        await slot.release()
