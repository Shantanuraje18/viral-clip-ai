"""
Ingestion: getting a source video onto local disk, whatever form it arrived in.
"""
from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)


class IngestionError(Exception):
    pass


def download_youtube_video(url: str) -> Path:
    """
    Download a YouTube (or other yt-dlp-supported) URL to local storage as a
    single progressive MP4, capped at 1080p to keep render times sane.
    """
    try:
        import yt_dlp
    except ImportError as exc:  # pragma: no cover
        raise IngestionError("yt-dlp is not installed") from exc

    out_template = str(settings.uploads_dir / "%(id)s.%(ext)s")
    ydl_opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "outtmpl": out_template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filepath = ydl.prepare_filename(info)
            # merge_output_format can change the extension post-download.
            mp4_path = Path(filepath).with_suffix(".mp4")
            return mp4_path if mp4_path.exists() else Path(filepath)
    except Exception as exc:
        raise IngestionError(f"Failed to download video from {url}: {exc}") from exc


def probe_video(path: Path) -> dict:
    """
    Run ffprobe and return {duration, width, height, fps} for a video file.
    Raises IngestionError on anything unreadable (corrupt upload, audio-only
    file mislabeled as .mp4, etc.) so the caller can fail the job cleanly
    instead of crashing deep inside an FFmpeg crop command later.
    """
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration",
        "-show_entries", "format=duration",
        "-of", "json",
        str(path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise IngestionError(f"ffprobe failed on {path}: {exc}") from exc

    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    if not streams:
        raise IngestionError(f"No video stream found in {path}")

    stream = streams[0]
    duration = float(data.get("format", {}).get("duration") or stream.get("duration") or 0)

    fps = 30.0
    rate = stream.get("r_frame_rate")
    if rate and "/" in rate:
        num, den = rate.split("/")
        if float(den) != 0:
            fps = float(num) / float(den)

    return {
        "duration": duration,
        "width": int(stream.get("width", 0)),
        "height": int(stream.get("height", 0)),
        "fps": fps,
    }
