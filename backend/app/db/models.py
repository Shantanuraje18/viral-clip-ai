"""
Database schema.

Videos              -- one row per source video (uploaded file or YouTube link)
ExtractedClips       -- one row per AI-selected viral segment generated from a Video

A Video moves through `status` as it works through the pipeline:
  PENDING -> DOWNLOADING -> TRANSCRIBING -> ANALYZING -> RENDERING -> COMPLETED
  (any step can instead transition straight to FAILED)
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class VideoStatus(str, enum.Enum):
    PENDING = "PENDING"
    DOWNLOADING = "DOWNLOADING"
    TRANSCRIBING = "TRANSCRIBING"
    ANALYZING = "ANALYZING"
    RENDERING = "RENDERING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class SourceType(str, enum.Enum):
    UPLOAD = "UPLOAD"
    YOUTUBE = "YOUTUBE"


class Video(Base):
    """A source long-form video (podcast, stream, lecture, etc.)."""

    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)

    # Where the source media came from.
    source_type: Mapped[SourceType] = mapped_column(Enum(SourceType), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)

    title: Mapped[str] = mapped_column(String(512), default="Untitled")
    original_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)

    status: Mapped[VideoStatus] = mapped_column(
        Enum(VideoStatus), default=VideoStatus.PENDING, nullable=False
    )
    status_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)

    # Full transcript, stored as JSON: list of {start, end, text, words: [...]}
    transcript: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    clips: Mapped[list["ExtractedClip"]] = relationship(
        back_populates="video", cascade="all, delete-orphan", order_by="ExtractedClip.score.desc()"
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        return f"<Video {self.id} status={self.status}>"


class ExtractedClip(Base):
    """A single AI-selected vertical short generated from a parent Video."""

    __tablename__ = "extracted_clips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    video_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )

    # Timestamps in the *source* video, in seconds.
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)

    # 0-100 "viral potential" score assigned by the LLM analysis step.
    score: Mapped[float] = mapped_column(Float, default=0.0)
    viral_title: Mapped[str] = mapped_column(String(256), default="")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    hook_type: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Path to the final, rendered 9:16 clip with burned-in subtitles.
    output_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    thumbnail_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    status: Mapped[VideoStatus] = mapped_column(
        Enum(VideoStatus), default=VideoStatus.PENDING, nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    video: Mapped["Video"] = relationship(back_populates="clips")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ExtractedClip {self.id} {self.start_time}-{self.end_time}>"
