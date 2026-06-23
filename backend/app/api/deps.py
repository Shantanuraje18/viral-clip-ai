from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.models import Video
from app.db.session import get_db

__all__ = ["get_db", "get_video_or_404"]


def get_video_or_404(video_id: str, db: Session = Depends(get_db)) -> Video:
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail=f"Video {video_id} not found")
    return video
