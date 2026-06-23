"""
Celery task: the actual pipeline orchestration.

One task (`process_video`) walks a Video through every stage end-to-end.
It's intentionally a single task rather than a chain of many small tasks --
each stage's output (transcript, clip candidates) is large-ish and stage
ordering is strict, so a monolithic task with clear try/except-per-stage
error handling is easier to reason about and debug than a Celery `chain` of
five tasks passing blobs of JSON through the result backend. (At higher
scale, splitting per-clip rendering into its own fanned-out subtask -- see
`render_single_clip` below, already factored out for exactly that reason --
is the natural next step.)
"""
from __future__ import annotations

import logging
from pathlib import Path

from app.core.celery_app import celery_app
from app.core.config import settings
from app.db.models import ExtractedClip, SourceType, Video, VideoStatus
from app.db.session import SessionLocal
from app.services import ai_analysis, ingestion, subtitles, transcription, video_processor
from app.services.smart_crop import compute_crop_plan

logger = logging.getLogger(__name__)


def _set_status(db, video: Video, status: VideoStatus, detail: str = "", progress: int | None = None):
    video.status = status
    video.status_detail = detail
    if progress is not None:
        video.progress_pct = progress
    db.add(video)
    db.commit()


def _fail(db, video: Video, error: Exception | str):
    if isinstance(error, Exception):
        logger.exception("Video %s failed", video.id)
    else:
        logger.error("Video %s failed: %s", video.id, error)
    video.status = VideoStatus.FAILED
    video.error_message = str(error)
    db.add(video)
    db.commit()


def render_single_clip(
    db,
    video: Video,
    candidate,
    crop_mode: str,
) -> ExtractedClip:
    """Render one LLM-selected candidate into a finished ExtractedClip row."""
    clip = ExtractedClip(
        video_id=video.id,
        start_time=candidate.start_time,
        end_time=candidate.end_time,
        score=candidate.score,
        viral_title=candidate.viral_title,
        reason=candidate.reason,
        hook_type=candidate.hook_type,
        status=VideoStatus.RENDERING,
    )
    db.add(clip)
    db.commit()

    try:
        source_path = Path(video.storage_path)
        crop_plan = compute_crop_plan(
            source_path, candidate.start_time, candidate.end_time, mode=crop_mode
        )

        words = subtitles.words_in_range(
            (video.transcript or {}).get("segments", []), candidate.start_time, candidate.end_time
        )
        ass_path = settings.subtitles_dir / f"{clip.id}.ass"
        subtitles.generate_word_by_word_ass(
            words, ass_path, play_res_x=settings.OUTPUT_WIDTH,
            play_res_y=settings.OUTPUT_HEIGHT, clip_offset=candidate.start_time,
        )

        output_path = settings.processed_dir / f"{clip.id}.mp4"
        video_processor.render_clip(
            source_path, candidate.start_time, candidate.end_time, crop_plan, output_path, ass_path
        )

        thumb_path = settings.processed_dir / f"{clip.id}_thumb.jpg"
        video_processor.generate_thumbnail(output_path, thumb_path)

        clip.output_path = str(output_path)
        clip.thumbnail_path = str(thumb_path)
        clip.status = VideoStatus.COMPLETED
    except Exception as exc:
        logger.exception("Clip %s render failed", clip.id)
        clip.status = VideoStatus.FAILED
        clip.error_message = str(exc)
    finally:
        db.add(clip)
        db.commit()

    return clip


@celery_app.task(name="process_video", bind=True)
def process_video(self, video_id: str, crop_mode: str = "static") -> str:
    """
    Full pipeline for one Video:
      DOWNLOADING (if YouTube) -> TRANSCRIBING -> ANALYZING -> RENDERING -> COMPLETED
    Any stage failure marks the Video FAILED with a stored error_message
    rather than letting the worker process crash or silently drop the job.
    """
    db = SessionLocal()
    try:
        video = db.get(Video, video_id)
        if video is None:
            logger.error("process_video: no such video %s", video_id)
            return "missing"

        # --- 1. Ingestion (download if needed, then probe for metadata) ---
        if video.source_type == SourceType.YOUTUBE and not video.storage_path:
            _set_status(db, video, VideoStatus.DOWNLOADING, "Downloading source video...", 5)
            try:
                path = ingestion.download_youtube_video(video.source_url)
            except ingestion.IngestionError as exc:
                return _fail(db, video, exc)
            video.storage_path = str(path)
            db.add(video)
            db.commit()

        try:
            meta = ingestion.probe_video(Path(video.storage_path))
        except ingestion.IngestionError as exc:
            return _fail(db, video, exc)
        video.duration_seconds = meta["duration"]
        video.width = meta["width"]
        video.height = meta["height"]
        video.fps = meta["fps"]
        db.add(video)
        db.commit()

        # --- 2. Transcription ---
        _set_status(db, video, VideoStatus.TRANSCRIBING, "Transcribing audio...", 25)
        try:
            transcript = transcription.transcribe(Path(video.storage_path))
        except transcription.TranscriptionError as exc:
            return _fail(db, video, exc)
        video.transcript = transcript
        db.add(video)
        db.commit()

        # --- 3. AI semantic analysis ---
        _set_status(db, video, VideoStatus.ANALYZING, "Finding viral moments...", 55)
        try:
            candidates = ai_analysis.analyze_transcript(transcript)
        except ai_analysis.AIAnalysisError as exc:
            return _fail(db, video, exc)

        # --- 4. Render each candidate clip ---
        _set_status(db, video, VideoStatus.RENDERING, f"Rendering {len(candidates)} clips...", 70)
        for i, candidate in enumerate(candidates):
            render_single_clip(db, video, candidate, crop_mode)
            video.progress_pct = 70 + int(30 * (i + 1) / max(1, len(candidates)))
            db.add(video)
            db.commit()

        _set_status(db, video, VideoStatus.COMPLETED, "Done.", 100)
        return "completed"

    except Exception as exc:  # belt-and-suspenders: never let a worker die silently
        video = db.get(Video, video_id)
        if video:
            _fail(db, video, exc)
        raise
    finally:
        db.close()
