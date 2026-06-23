from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import ExtractedClip
from app.schemas.clip import ClipRead

router = APIRouter(prefix="/clips", tags=["clips"])


def _get_clip_or_404(clip_id: str, db: Session) -> ExtractedClip:
    clip = db.get(ExtractedClip, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail=f"Clip {clip_id} not found")
    return clip


@router.get("/video/{video_id}", response_model=list[ClipRead])
def list_clips_for_video(video_id: str, db: Session = Depends(get_db)):
    rows = db.execute(
        select(ExtractedClip)
        .where(ExtractedClip.video_id == video_id)
        .order_by(ExtractedClip.score.desc())
    ).scalars().all()
    return rows


@router.get("/{clip_id}", response_model=ClipRead)
def get_clip(clip_id: str, db: Session = Depends(get_db)):
    return _get_clip_or_404(clip_id, db)


@router.get("/{clip_id}/download")
def download_clip(clip_id: str, db: Session = Depends(get_db)):
    clip = _get_clip_or_404(clip_id, db)
    if not clip.output_path or not Path(clip.output_path).exists():
        raise HTTPException(status_code=409, detail="Clip is not rendered yet")
    filename = f"{clip.viral_title or 'clip'}.mp4".replace("/", "-")
    return FileResponse(clip.output_path, media_type="video/mp4", filename=filename)


@router.get("/{clip_id}/thumbnail")
def download_thumbnail(clip_id: str, db: Session = Depends(get_db)):
    clip = _get_clip_or_404(clip_id, db)
    if not clip.thumbnail_path or not Path(clip.thumbnail_path).exists():
        raise HTTPException(status_code=409, detail="Thumbnail not available yet")
    return FileResponse(clip.thumbnail_path, media_type="image/jpeg")
