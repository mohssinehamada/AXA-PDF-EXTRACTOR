from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Optional

CACHE_DIR = Path(os.getenv("AXA_CACHE_DIR", "data/cache"))
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _key_to_path(doc_hash: str, page_index: int, mode: str) -> Path:
    sub = CACHE_DIR / doc_hash / mode
    sub.mkdir(parents=True, exist_ok=True)
    return sub / f"{page_index}.txt"


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def get(doc_hash: str, page_index: int, mode: str) -> Optional[str]:
    p = _key_to_path(doc_hash, page_index, mode)
    if p.exists():
        return p.read_text(encoding="utf-8", errors="ignore")
    return None


def set(doc_hash: str, page_index: int, mode: str, value: str) -> None:
    p = _key_to_path(doc_hash, page_index, mode)
    p.write_text(value or "", encoding="utf-8")
