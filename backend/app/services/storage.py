"""
Storage abstraction.

MVP uses the local filesystem (STORAGE_BACKEND=local). The interface is
intentionally narrow so swapping in S3/GCS later means writing one new class,
not touching every call site. For an actual S3Storage implementation, swap
these for boto3 upload_file/download_file calls and have save_upload return
an s3:// URI instead of a local path.
"""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings


class LocalStorage:
    def save_upload(self, file: UploadFile, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        ext = Path(file.filename or "upload.mp4").suffix or ".mp4"
        dest_path = dest_dir / f"{uuid.uuid4()}{ext}"
        with dest_path.open("wb") as out_file:
            shutil.copyfileobj(file.file, out_file)
        return dest_path


storage = LocalStorage()
