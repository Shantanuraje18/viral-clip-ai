"""
Subtitle generation.

We use the ASS (Advanced SubStation Alpha) format rather than plain SRT
because SRT can't express per-word highlight timing or styling -- it's
strictly "one block of text visible from time A to time B". ASS lets us:
  - emit one subtitle "event" per word, so only the currently-spoken word
    is on screen (the classic snappy Reels/CapCut look), and
  - style it directly (bold, uppercase, a high-contrast highlight color,
    outline, positioned in the safe zone) without any post-processing.

FFmpeg burns ASS natively via the `ass` filter (libass), so there's no need
for a separate rendering pass.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class SubtitleStyle:
    font_name: str = "Arial Black"
    font_size: int = 90  # tuned for a 1080x1920 (PlayResY=1920) canvas
    primary_color: str = "&H00FFFFFF"  # white (ASS uses AABBGGRR hex)
    highlight_color: str = "&H0000D7FF"  # vivid amber/yellow, the "active word" pop color
    outline_color: str = "&H00000000"  # black outline
    outline_width: int = 6
    # Vertical position as a fraction of frame height from the bottom,
    # keeping captions inside the safe zone above app UI chrome on Shorts/Reels.
    margin_v_fraction: float = 0.18


def _seconds_to_ass_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_header(style: SubtitleStyle, play_res_x: int, play_res_y: int) -> str:
    # style.font_size / style.outline_width are tuned for a 1920px-tall canvas;
    # scale proportionally for other output resolutions.
    scale = play_res_y / 1920
    font_size = max(1, round(style.font_size * scale))
    outline = max(1, round(style.outline_width * scale))
    margin_v = int(play_res_y * style.margin_v_fraction)
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,{style.font_name},{font_size},{style.primary_color},{style.primary_color},{style.outline_color},&H00000000,1,0,0,0,100,100,0,0,1,{outline},0,2,40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def generate_word_by_word_ass(
    words: list[dict],
    output_path: Path,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
    style: SubtitleStyle | None = None,
    clip_offset: float = 0.0,
) -> Path:
    """
    Build an ASS file where exactly one word is visible at a time, in
    uppercase, with the active word styled in `highlight_color`.

    `words` must be the flat list of {"word", "start", "end"} dicts (already
    cut down to just the words inside the target clip, with timestamps still
    relative to the *source* video). `clip_offset` (the clip's start_time)
    is subtracted so timestamps end up relative to the clip itself, since
    that's the timeline FFmpeg will be burning subtitles onto.
    """
    style = style or SubtitleStyle()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [_ass_header(style, play_res_x, play_res_y)]
    for w in words:
        start = w["start"] - clip_offset
        end = w["end"] - clip_offset
        if end <= 0:
            continue
        start = max(0.0, start)
        text = w["word"].strip().upper()
        if not text:
            continue
        # \c sets the highlight color directly on this single-word event;
        # each word gets its own start/end window so only it is on screen.
        ass_text = f"{{\\c{style.highlight_color}}}{text}"
        lines.append(
            f"Dialogue: 0,{_seconds_to_ass_timestamp(start)},{_seconds_to_ass_timestamp(end)},"
            f"Word,,0,0,0,,{ass_text}"
        )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def words_in_range(transcript_segments: list[dict], start: float, end: float) -> list[dict]:
    """Flatten a transcript's segments into the words falling within [start, end)."""
    words: list[dict] = []
    for seg in transcript_segments:
        for w in seg.get("words", []):
            if start <= w["start"] < end:
                words.append(w)
    return words
