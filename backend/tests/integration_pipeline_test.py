"""
Full pipeline integration test.

Mocks only the two external-API-dependent steps (Whisper transcription and
the LLM analysis call) since this sandbox has no model weights / API keys.
Everything else -- DB writes, status transitions, ffmpeg cropping, MediaPipe
face tracking, ASS subtitle burn-in, file output -- runs for real against
the synthetic source video we generated earlier.
"""
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db import models  # noqa: F401 ensure models register on Base.metadata
from app.db.base import Base
from app.db.models import SourceType, Video, VideoStatus
from app.db.session import SessionLocal, engine
from app.schemas.clip import LLMClipCandidate
from app.workers import tasks

Base.metadata.create_all(bind=engine)

# Copy our synthetic 10s test video into the real uploads dir, just like an upload would land there.
SRC = Path("/tmp/vtest/source_16x9.mp4")
uploads_dir = Path("storage/uploads")
uploads_dir.mkdir(parents=True, exist_ok=True)
dest = uploads_dir / "integration_test_source.mp4"
shutil.copy(SRC, dest)

db = SessionLocal()
video = Video(
    source_type=SourceType.UPLOAD,
    title="Integration Test Video",
    original_filename="integration_test_source.mp4",
    storage_path=str(dest),
)
db.add(video)
db.commit()
db.refresh(video)
video_id = video.id
db.close()
print(f"Created Video {video_id}")

FAKE_TRANSCRIPT = {
    "language": "en",
    "segments": [
        {
            "start": 0.0, "end": 4.0, "text": "this is a test clip about viral videos",
            "words": [
                {"word": "this", "start": 0.0, "end": 0.3},
                {"word": "is", "start": 0.31, "end": 0.5},
                {"word": "a", "start": 0.51, "end": 0.6},
                {"word": "test", "start": 0.61, "end": 1.0},
                {"word": "clip", "start": 1.1, "end": 1.5},
                {"word": "about", "start": 1.6, "end": 2.0},
                {"word": "viral", "start": 2.1, "end": 2.5},
                {"word": "videos", "start": 2.6, "end": 3.0},
            ],
        },
        {
            "start": 4.0, "end": 9.0, "text": "and here is the punchline that lands",
            "words": [
                {"word": "and", "start": 4.0, "end": 4.2},
                {"word": "here", "start": 4.3, "end": 4.6},
                {"word": "is", "start": 4.61, "end": 4.8},
                {"word": "the", "start": 4.81, "end": 5.0},
                {"word": "punchline", "start": 5.1, "end": 5.6},
                {"word": "that", "start": 5.7, "end": 6.0},
                {"word": "lands", "start": 6.1, "end": 6.5},
            ],
        },
    ],
}

FAKE_CANDIDATES = [
    LLMClipCandidate(
        start_time=0.0, end_time=4.0, score=88.0,
        viral_title="You Won't Believe This Test Clip",
        reason="Strong hook in first 3 seconds.", hook_type="punchline",
    ),
]

with patch("app.services.transcription.transcribe", return_value=FAKE_TRANSCRIPT), \
     patch("app.services.ai_analysis.analyze_transcript", return_value=FAKE_CANDIDATES):
    result = tasks.process_video(video_id, crop_mode="static")
    print("Task result:", result)

db = SessionLocal()
video = db.get(Video, video_id)
print("\n--- Final Video state ---")
print("status:", video.status, "| progress:", video.progress_pct, "| error:", video.error_message)
print("duration:", video.duration_seconds, "size:", video.width, "x", video.height)
assert video.status == VideoStatus.COMPLETED, f"Expected COMPLETED, got {video.status}: {video.error_message}"

print("\n--- Clips ---")
for clip in video.clips:
    print(f"clip {clip.id}: [{clip.start_time}-{clip.end_time}] score={clip.score} "
          f"title='{clip.viral_title}' status={clip.status} output={clip.output_path}")
    assert clip.status == VideoStatus.COMPLETED, clip.error_message
    assert Path(clip.output_path).exists() and Path(clip.output_path).stat().st_size > 0
    assert Path(clip.thumbnail_path).exists()

db.close()
print("\nFULL PIPELINE INTEGRATION TEST PASSED")
