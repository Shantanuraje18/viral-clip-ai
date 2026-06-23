# Viral Clip AI

> Automatically extract viral-worthy vertical shorts (9:16) from long-form video — podcasts, streams, lectures — using AI-powered semantic analysis, face-tracking smart crop, and word-by-word animated captions.

---

## System Architecture

```
User (Browser)
      │
      │  Upload MP4 / YouTube URL
      ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Next.js 14 (Port 3000)                      │
│  - Upload zone (drag-and-drop + YouTube URL)                    │
│  - Live-polling video list (React Query, refetch every 2-3s)    │
│  - Per-video detail page with ranked clip grid + download       │
└────────────────────────┬────────────────────────────────────────┘
                         │ HTTP POST /api/v1/videos/upload
                         │ HTTP POST /api/v1/videos/from-url
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI (Port 8000)                          │
│  - POST /api/v1/videos/upload      → saves file, queues task    │
│  - POST /api/v1/videos/from-url    → saves URL,  queues task    │
│  - GET  /api/v1/videos/{id}        → status poll, clips list    │
│  - GET  /api/v1/clips/{id}/download → FileResponse (MP4)        │
└───────────────────────┬─────────────────────────────────────────┘
                        │ process_video.delay(video_id)
                        ▼
               ┌────────────────┐
               │  Redis broker  │
               └───────┬────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────────┐
│               Celery Worker (concurrency=2)                     │
│                                                                 │
│  1. DOWNLOADING   yt-dlp (YouTube) or already on disk          │
│  2. TRANSCRIBING  faster-whisper (word-level timestamps)        │
│  3. ANALYZING     Claude / GPT-4o → structured JSON clips      │
│  4. RENDERING     per clip:                                     │
│       a. MediaPipe face detection → CropPlan (static|dynamic)  │
│       b. ASS subtitle file (word-by-word karaoke timing)       │
│       c. FFmpeg: crop + scale 1080x1920 + burn subtitles       │
│       d. Generate JPEG thumbnail                               │
│                                                                 │
└────────────────────────┬────────────────────────────────────────┘
                         │ write rendered .mp4 / .ass / .jpg
                         ▼
              ┌──────────────────┐
              │  Local storage   │  (swap for S3 via STORAGE_BACKEND=s3)
              │  ./storage/      │
              │    uploads/      │
              │    processed/    │
              │    subtitles/    │
              └──────────────────┘
                         │ read via FileResponse
                         ▼
              GET /api/v1/clips/{id}/download → browser
```

---

## Quick Start (local dev, no Docker)

### Prerequisites
- Python 3.12+
- Node.js 20+
- FFmpeg installed (`ffmpeg` and `ffprobe` on PATH)
- Redis running on `localhost:6379`

### 1. Backend

```bash
cd backend
cp .env.example .env
# Fill in ANTHROPIC_API_KEY (or OPENAI_API_KEY + LLM_PROVIDER=openai)
# For local transcription: pip install faster-whisper (requires ~500MB model download on first run)
# Alternatively: set TRANSCRIPTION_BACKEND=openai_api and OPENAI_API_KEY

pip install -r requirements.txt

# Start API server
python -m uvicorn app.main:app --reload --port 8000

# In a separate terminal: start Celery worker
python -m celery -A app.core.celery_app:celery_app worker --loglevel=info --concurrency=2
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev    # → http://localhost:3000
```

---

## Docker (full stack)

```bash
cp backend/.env.example backend/.env
# Fill in ANTHROPIC_API_KEY / OPENAI_API_KEY in backend/.env

docker compose up --build

# Scale workers for higher throughput:
docker compose up --build --scale celery-worker=4
```

---

## Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | `anthropic` or `openai` |
| `ANTHROPIC_API_KEY` | — | Required if `LLM_PROVIDER=anthropic` |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-6` | Anthropic model ID |
| `OPENAI_API_KEY` | — | Required if `LLM_PROVIDER=openai` |
| `TRANSCRIPTION_BACKEND` | `faster_whisper` | `faster_whisper` or `openai_api` |
| `WHISPER_MODEL_SIZE` | `small` | `tiny` / `small` / `medium` / `large` |
| `MIN_CLIP_SECONDS` | `30` | Minimum clip length the LLM may select |
| `MAX_CLIP_SECONDS` | `60` | Maximum clip length |
| `OUTPUT_WIDTH` | `1080` | Final clip pixel width |
| `OUTPUT_HEIGHT` | `1920` | Final clip pixel height (9:16) |
| `STORAGE_BACKEND` | `local` | `local` or `s3` |
| `DATABASE_URL` | SQLite | Postgres URL for production |

---

## Running Tests

```bash
cd backend

# Unit + integration (3/3 green, ~10s):
python -m pytest tests/test_api_pipeline.py -v

# Standalone integration smoke test (no pytest required):
python tests/integration_pipeline_test.py
```

---

## Hard-Won Engineering Notes

These aren't hypothetical — each was a real bug fixed during development:

### 1. `CropSample` vs `CropKeyframe` — coordinate mixup
`CropSample.center_x` is the raw face-center x in the source frame.  
`CropKeyframe.x` is the final, clamped **top-left** x of the crop window.  
They're different by `crop_w // 2`. Keep them as separate dataclasses; conflating them produces a crop window that's 300+ pixels off and silently passes the FFmpeg encode without error.

### 2. FFmpeg filtergraph comma escaping
The dynamic crop x-expression is a nested `if(lt(t,...),...)` chain.  
Commas inside this expression are also FFmpeg's **filter-chain separator**. Without escaping (`\\,`), the parser silently truncates the expression at the first comma, leaving a static crop. Fixed in `video_processor.build_filter_chain`.

### 3. ASS font-size scaling: use floats, not integer division
`style.font_size * (play_res_y // 1080)` → for a 1920px canvas, `1920 // 1080 = 1` (integer floor = **1x**).  
The correct calculation is `round(style.font_size * (play_res_y / 1920))`.

### 4. MediaPipe 0.10.3x dropped `mp.solutions`
`mp.solutions.face_detection` was removed in 0.10.20+. **Pin to 0.10.14** in both `requirements.txt` and `Dockerfile`. The 0.10.14 wheel ships `mediapipe/python/solutions/face_detection.py`.

### 5. SQLite "readonly database" after file deletion
Deleting `storage/app.db` while a live uvicorn process holds the file open produces "attempt to write a readonly database" on the next request. Always **restart uvicorn** after deleting the DB file. For production, use Postgres where this issue doesn't arise.

### 6. `celery_app.send_task(name)` ignores `task_always_eager`
String-based `send_task("process_video", ...)` bypasses `task_always_eager=True` (used in tests to run tasks synchronously in-process). Import the task object and call `.delay()` instead — this respects `task_always_eager` and is also more type-safe.

---

## Production Checklist

- [ ] Switch `DATABASE_URL` to Postgres (add Alembic for migrations)
- [ ] Set `STORAGE_BACKEND=s3` and configure S3 credentials
- [ ] Put a CDN (CloudFront / Cloudflare) in front of the `/clips/{id}/download` endpoint for high-traffic scenarios
- [ ] Add `CELERY_TASK_ALWAYS_EAGER=false` and run real workers (not eager mode)
- [ ] Set `SECRET_KEY` to a real random value
- [ ] Configure `CORS_ORIGINS` to your production frontend domain only
- [ ] Add Alembic: `pip install alembic && alembic init migrations`
- [ ] GPU instance for the Celery worker cuts FFmpeg render time 3–5×

---

## File Structure

```
viral-clip-ai/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, lifespan, CORS
│   │   ├── core/
│   │   │   ├── config.py        # Pydantic-settings config (one place for all env vars)
│   │   │   └── celery_app.py    # Celery instance + tuning
│   │   ├── db/
│   │   │   ├── base.py          # DeclarativeBase
│   │   │   ├── session.py       # Engine + get_db() dependency
│   │   │   └── models.py        # Video + ExtractedClip ORM models
│   │   ├── schemas/
│   │   │   ├── video.py         # Request/response Pydantic schemas
│   │   │   └── clip.py          # ClipRead + LLMClipCandidate (the JSON contract)
│   │   ├── api/routes/
│   │   │   ├── videos.py        # Upload + YouTube + list/detail/delete
│   │   │   └── clips.py         # List / detail / download / thumbnail
│   │   ├── services/
│   │   │   ├── ingestion.py     # yt-dlp download + ffprobe metadata
│   │   │   ├── transcription.py # faster-whisper + OpenAI Whisper API
│   │   │   ├── ai_analysis.py   # LLM system prompt + Claude/GPT-4o call + Pydantic validation
│   │   │   ├── smart_crop.py    # MediaPipe face detection → CropPlan → FFmpeg x-expression
│   │   │   ├── subtitles.py     # Word-by-word ASS karaoke subtitle generator
│   │   │   ├── video_processor.py # FFmpeg render + thumbnail
│   │   │   └── storage.py       # LocalStorage (save_upload)
│   │   └── workers/
│   │       └── tasks.py         # process_video Celery task (full pipeline)
│   ├── tests/
│   │   ├── test_api_pipeline.py        # Pytest: HTTP API full-pipeline (3 tests)
│   │   └── integration_pipeline_test.py # Standalone smoke test
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── app/
│   │   ├── layout.tsx           # Root layout + ReactQuery provider
│   │   ├── page.tsx             # Home: upload zone + video list
│   │   ├── globals.css
│   │   └── videos/[id]/page.tsx # Detail: pipeline status + clip grid
│   ├── components/ui/
│   │   ├── UploadZone.tsx       # Drag-and-drop file + YouTube URL input
│   │   ├── VideoCard.tsx        # Video list item with status + progress
│   │   ├── ClipCard.tsx         # Clip with score ring + download button
│   │   ├── StatusBadge.tsx      # Colour-coded pipeline stage badge
│   │   └── ProgressBar.tsx      # Animated progress bar
│   ├── lib/api.ts               # Typed axios API client
│   ├── Dockerfile
│   └── package.json
│
└── docker-compose.yml           # One-command full-stack launch
```
