from __future__ import annotations

from pydantic import BaseModel, Field

from app.db.models import VideoStatus


class ClipRead(BaseModel):
    id: str
    video_id: str
    start_time: float
    end_time: float
    score: float
    viral_title: str
    reason: str | None = None
    hook_type: str | None = None
    output_path: str | None = None
    thumbnail_path: str | None = None
    status: VideoStatus

    model_config = {"from_attributes": True}

    @property
    def duration(self) -> float:
        return round(self.end_time - self.start_time, 2)


class LLMClipCandidate(BaseModel):
    """
    The exact shape we require back from the LLM analysis step, enforced
    with Pydantic so a malformed response fails validation immediately
    rather than corrupting downstream FFmpeg cuts.
    """

    start_time: float = Field(..., ge=0, description="Clip start, seconds into the source video")
    end_time: float = Field(..., gt=0, description="Clip end, seconds into the source video")
    score: float = Field(..., ge=0, le=100, description="Predicted viral potential, 0-100")
    viral_title: str = Field(..., min_length=1, max_length=120)
    reason: str = Field(default="", description="One-sentence justification for the score")
    hook_type: str = Field(
        default="other",
        description="One of: story, controversial_take, punchline, emotional, educational, other",
    )


class LLMAnalysisResponse(BaseModel):
    clips: list[LLMClipCandidate]
