"""
End-to-end API test: upload -> (mocked transcription + AI analysis) ->
real ffmpeg crop/subtitle-burn -> COMPLETED, all driven through the actual
FastAPI HTTP layer. Celery's `task_always_eager` makes `send_task` run
synchronously in-process, so no separate worker process is needed for tests.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.celery_app import celery_app
from app.schemas.clip import LLMClipCandidate

SAMPLE_VIDEO = Path("/tmp/vtest/source_16x9.mp4")

FAKE_TRANSCRIPT = {
    "language": "en",
    "segments": [
        {
            "start": 0.0, "end": 4.0, "text": "this is a test clip",
            "words": [
                {"word": "this", "start": 0.0, "end": 0.3},
                {"word": "is", "start": 0.31, "end": 0.5},
                {"word": "a", "start": 0.51, "end": 0.6},
                {"word": "test", "start": 0.61, "end": 1.0},
                {"word": "clip", "start": 1.1, "end": 1.5},
            ],
        }
    ],
}

FAKE_CANDIDATES = [
    LLMClipCandidate(
        start_time=0.0, end_time=4.0, score=91.0,
        viral_title="This Test Clip Will Shock You",
        reason="Clean hook, self-contained.", hook_type="punchline",
    )
]


@pytest.fixture(scope="module", autouse=True)
def eager_celery():
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield
    celery_app.conf.task_always_eager = False


@pytest.fixture()
def client():
    from app.db import models  # noqa: F401 -- ensure models are registered on Base.metadata
    from app.db.base import Base
    from app.db.session import engine
    from app.main import app

    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


def test_full_pipeline_success(client):
    assert SAMPLE_VIDEO.exists(), "run the synthetic-source generation step first"

    with patch("app.services.transcription.transcribe", return_value=FAKE_TRANSCRIPT), \
         patch("app.services.ai_analysis.analyze_transcript", return_value=FAKE_CANDIDATES):
        with SAMPLE_VIDEO.open("rb") as f:
            resp = client.post(
                "/api/v1/videos/upload",
                files={"file": ("source_16x9.mp4", f, "video/mp4")},
                data={"crop_mode": "static"},
            )
        assert resp.status_code == 202, resp.text
        video_id = resp.json()["video_id"]

        detail = client.get(f"/api/v1/videos/{video_id}").json()
        assert detail["status"] == "COMPLETED", detail
        assert detail["duration_seconds"] == pytest.approx(10.0, abs=0.5)
        assert len(detail["clips"]) == 1

        clip = detail["clips"][0]
        assert clip["viral_title"] == "This Test Clip Will Shock You"
        assert clip["status"] == "COMPLETED"
        assert Path(clip["output_path"]).exists()

        download = client.get(f"/api/v1/clips/{clip['id']}/download")
        assert download.status_code == 200
        assert download.headers["content-type"] == "video/mp4"
        assert len(download.content) > 0


def test_video_not_found(client):
    resp = client.get("/api/v1/videos/does-not-exist")
    assert resp.status_code == 404


def test_upload_rejects_bad_extension(client):
    resp = client.post(
        "/api/v1/videos/upload",
        files={"file": ("not_a_video.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400
