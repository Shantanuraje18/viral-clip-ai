from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, HttpUrl

from app.db.models import SourceType, VideoStatus
from app.schemas.clip import ClipRead


class VideoFromURLRequest(BaseModel):
    url: HttpUrl


class VideoRead(BaseModel):
    id: str
    source_type: SourceType
    source_url: str | None = None
    title: str
    original_filename: str | None = None
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    status: VideoStatus
    status_detail: str | None = None
    progress_pct: int
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class VideoDetail(VideoRead):
    clips: list[ClipRead] = []


class VideoCreatedResponse(BaseModel):
    video_id: str
    status: VideoStatus
    message: str = "Video accepted. Processing started in the background."
