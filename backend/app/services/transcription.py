"""
Transcription service.

Returns a normalized structure regardless of backend:

    {
      "segments": [
        {
          "start": 12.34, "end": 15.10, "text": "this is the segment",
          "words": [
            {"word": "this", "start": 12.34, "end": 12.50},
            {"word": "is",   "start": 12.51, "end": 12.60},
            ...
          ]
        },
        ...
      ],
      "language": "en",
    }

Word-level timestamps (`words`) are what let the subtitle generator burn in
the snappy word-by-word "Reels style" captions instead of static
sentence-at-a-time subtitles -- each word's start/end maps directly to an
ASS karaoke timing tag.

Two backends are supported:
  - "faster_whisper": runs locally (CPU or GPU), no per-minute API cost,
    but requires downloading a model file on first run.
  - "openai_api": calls OpenAI's hosted Whisper endpoint
    (`whisper-1`, `response_format="verbose_json"`,
    `timestamp_granularities=["word"]`). No local model, costs per minute,
    simplest to deploy.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_faster_whisper_model = None  # lazily loaded, process-wide singleton


class TranscriptionError(Exception):
    pass


def _get_faster_whisper_model():
    global _faster_whisper_model
    if _faster_whisper_model is None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError(
                "faster-whisper is not installed. Run `pip install faster-whisper`, "
                "or set TRANSCRIPTION_BACKEND=openai_api to use the hosted API instead."
            ) from exc
        logger.info("Loading faster-whisper model '%s' (first call only)...", settings.WHISPER_MODEL_SIZE)
        _faster_whisper_model = WhisperModel(
            settings.WHISPER_MODEL_SIZE, device="auto", compute_type="auto"
        )
    return _faster_whisper_model


def _transcribe_with_faster_whisper(audio_path: Path) -> dict[str, Any]:
    model = _get_faster_whisper_model()
    # word_timestamps=True is the whole point: without it we'd only get
    # sentence-level start/end and couldn't build word-by-word captions.
    segments_iter, info = model.transcribe(
        str(audio_path),
        word_timestamps=True,
        vad_filter=True,
    )

    segments = []
    for seg in segments_iter:
        words = [
            {"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)}
            for w in (seg.words or [])
        ]
        segments.append(
            {
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "text": seg.text.strip(),
                "words": words,
            }
        )
    return {"segments": segments, "language": info.language}


def _transcribe_with_openai_api(audio_path: Path) -> dict[str, Any]:
    if not settings.OPENAI_API_KEY:
        raise TranscriptionError("OPENAI_API_KEY is not set but TRANSCRIPTION_BACKEND=openai_api")

    from openai import OpenAI

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    with audio_path.open("rb") as f:
        resp = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="verbose_json",
            timestamp_granularities=["word"],
        )

    # verbose_json gives top-level `words` (flat) rather than per-segment;
    # bucket them back into segments so downstream code has one shape to deal with.
    words = [{"word": w.word, "start": w.start, "end": w.end} for w in (resp.words or [])]
    segments = []
    for seg in resp.segments or []:
        seg_words = [w for w in words if seg.start <= w["start"] < seg.end]
        segments.append(
            {"start": seg.start, "end": seg.end, "text": seg.text.strip(), "words": seg_words}
        )
    return {"segments": segments, "language": getattr(resp, "language", "en")}


def transcribe(video_path: Path) -> dict[str, Any]:
    """Transcribe a video file's audio track with word-level timestamps."""
    if not video_path.exists():
        raise TranscriptionError(f"File not found: {video_path}")

    backend = settings.TRANSCRIPTION_BACKEND
    if backend == "faster_whisper":
        return _transcribe_with_faster_whisper(video_path)
    elif backend == "openai_api":
        return _transcribe_with_openai_api(video_path)
    raise TranscriptionError(f"Unknown TRANSCRIPTION_BACKEND: {backend}")
