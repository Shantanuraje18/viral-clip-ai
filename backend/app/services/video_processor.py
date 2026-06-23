"""
Video processor: the part that actually shells out to FFmpeg to cut a
segment, crop it to 9:16 (statically or following the smart-crop plan), and
burn in the word-by-word ASS subtitles -- all in a single encode pass so we
don't pay for multiple full re-encodes of the same clip.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from app.core.config import settings
from app.services.smart_crop import CropPlan, crop_plan_to_ffmpeg_x_expr

logger = logging.getLogger(__name__)


class VideoProcessingError(Exception):
    pass


def _escape_filter_path(path: Path) -> str:
    """
    Escape a filesystem path for safe use as an argument *inside* an FFmpeg
    `-vf` filtergraph string (e.g. the `ass=filename` filter). FFmpeg's
    filter parser treats `:`, `\\`, and `'` specially, so a path containing
    any of those (Windows drive letters, special characters) would otherwise
    break the filtergraph or silently load the wrong file.
    """
    s = str(path)
    s = s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    return s


def build_filter_chain(
    crop_plan: CropPlan,
    output_w: int,
    output_h: int,
    ass_path: Path | None,
) -> str:
    x_expr = crop_plan_to_ffmpeg_x_expr(crop_plan)
    # Commas inside the eval expression (from nested if(lt(t,...),...)) would
    # otherwise be parsed as filter-chain separators by FFmpeg's filtergraph
    # parser, silently truncating the expression -- escape them.
    x_expr = x_expr.replace(",", "\\,")
    # crop=w:h:x:y -- x can be a plain int (static) or an eval expression
    # (dynamic); FFmpeg's crop filter accepts expressions directly here.
    filters = [
        f"crop={crop_plan.crop_w}:{crop_plan.crop_h}:{x_expr}:{crop_plan.y}",
        f"scale={output_w}:{output_h}",
        f"setsar=1",
    ]
    if ass_path is not None:
        filters.append(f"ass='{_escape_filter_path(ass_path)}'")
    return ",".join(filters)


def render_clip(
    source_path: Path,
    start: float,
    end: float,
    crop_plan: CropPlan,
    output_path: Path,
    ass_path: Path | None = None,
    output_w: int | None = None,
    output_h: int | None = None,
) -> Path:
    """
    Cut [start, end) out of `source_path`, crop+scale to vertical, burn
    subtitles, and write the result to `output_path`. Raises
    VideoProcessingError with FFmpeg's stderr on any failure so the caller
    can surface a real reason instead of a generic "render failed".
    """
    output_w = output_w or settings.OUTPUT_WIDTH
    output_h = output_h or settings.OUTPUT_HEIGHT
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = round(end - start, 3)
    if duration <= 0:
        raise VideoProcessingError(f"Invalid clip duration: start={start} end={end}")

    filter_chain = build_filter_chain(crop_plan, output_w, output_h, ass_path)

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", str(source_path),
        "-t", str(duration),
        "-vf", filter_chain,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(output_path),
    ]

    logger.info("Rendering clip: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise VideoProcessingError(
            f"FFmpeg render failed (exit {result.returncode}):\n{result.stderr[-4000:]}"
        )
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise VideoProcessingError("FFmpeg reported success but produced no output file")
    return output_path


def generate_thumbnail(clip_path: Path, output_path: Path, at_second: float = 0.3) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(at_second),
        "-i", str(clip_path),
        "-frames:v", "1",
        "-q:v", "2",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise VideoProcessingError(f"Thumbnail generation failed:\n{result.stderr[-2000:]}")
    return output_path
