from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_video_or_404
from app.core.config import settings
from app.db.models import SourceType, Video
from app.schemas.video import VideoCreatedResponse, VideoDetail, VideoFromURLRequest, VideoRead
from app.services.storage import storage
from app.workers.tasks import process_video

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/videos", tags=["videos"])

ALLOWED_UPLOAD_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024 * 1024  # 5 GB, matches the "heavy media files" use case


@router.post("/upload", response_model=VideoCreatedResponse, status_code=202)
async def upload_video(
    file: UploadFile = File(...),
    crop_mode: str = "static",
    db: Session = Depends(get_db),
):
    """Accept a local video upload and kick off the processing pipeline in the background."""
    suffix = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if suffix not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {sorted(ALLOWED_UPLOAD_EXTENSIONS)}",
        )

    video = Video(source_type=SourceType.UPLOAD, title=file.filename or "Untitled", original_filename=file.filename)
    try:
        saved_path = storage.save_upload(file, settings.uploads_dir)
    except Exception as exc:
        logger.exception("Upload save failed")
        raise HTTPException(status_code=500, detail=f"Failed to save upload: {exc}") from exc

    video.storage_path = str(saved_path)
    db.add(video)
    db.commit()
    db.refresh(video)

    process_video.delay(video.id, crop_mode)

    return VideoCreatedResponse(video_id=video.id, status=video.status)


@router.post("/from-url", response_model=VideoCreatedResponse, status_code=202)
async def create_video_from_url(
    payload: VideoFromURLRequest,
    crop_mode: str = "static",
    db: Session = Depends(get_db),
):
    """Accept a YouTube (or other yt-dlp-supported) URL and kick off the pipeline."""
    video = Video(source_type=SourceType.YOUTUBE, source_url=str(payload.url), title=str(payload.url))
    db.add(video)
    db.commit()
    db.refresh(video)

    process_video.delay(video.id, crop_mode)

    return VideoCreatedResponse(video_id=video.id, status=video.status)


@router.get("", response_model=list[VideoRead])
def list_videos(db: Session = Depends(get_db), limit: int = 50, offset: int = 0):
    rows = db.execute(
        select(Video).order_by(Video.created_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    return rows


@router.get("/{video_id}", response_model=VideoDetail)
def get_video(video: Video = Depends(get_video_or_404)):
    """Poll this for pipeline status (`status`/`status_detail`/`progress_pct`) and, once
    COMPLETED, the generated clips."""
    return video


@router.delete("/{video_id}", status_code=204)
def delete_video(video: Video = Depends(get_video_or_404), db: Session = Depends(get_db)):
    db.delete(video)
    db.commit()
