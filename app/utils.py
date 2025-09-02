from __future__ import annotations

import mimetypes
import os
import uuid

MAX_FILE_MB = float(os.getenv("MAX_UPLOAD_MB", "25"))
ALLOWED_MIME = {"application/pdf"}


def validate_upload(filename: str, content: bytes) -> None:
    if len(content) > MAX_FILE_MB * 1024 * 1024:
        raise ValueError(f"File too large (>{MAX_FILE_MB} MB)")
    mime, _ = mimetypes.guess_type(filename)
    if mime not in ALLOWED_MIME:
        raise ValueError("Only PDF files are allowed")


def new_correlation_id() -> str:
    return uuid.uuid4().hex[:12]
