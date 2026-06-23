"""
Celery app instance.

Run a worker with:
    celery -A app.core.celery_app:celery_app worker --loglevel=info --concurrency=2

Why a separate worker process at all? Smart-cropping + Whisper + FFmpeg
rendering for a single 60s clip can easily take 10-60+ seconds of CPU time.
Doing that inline inside a FastAPI request handler would block the event
loop and time out the HTTP request. Celery lets the API respond instantly
with "accepted, processing in background" while workers (which can be
scaled horizontally, independently of the API) grind through the actual
video work.
"""
from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "viral_clip_ai",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    # Long-running video jobs: don't let the broker think a worker died
    # just because it hasn't ack'd in the default window.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    # FFmpeg/Whisper jobs can run long; give them generous limits before
    # Celery forcibly kills the task.
    task_time_limit=60 * 30,
    task_soft_time_limit=60 * 25,
)
