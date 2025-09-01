from __future__ import annotations

from typing import Dict, Tuple

_Key = Tuple[str, int, str]  # (document_path, page_index, mode)

_cache: Dict[_Key, str] = {}


def get_cached(document_path: str, page_index: int, mode: str) -> str | None:
    return _cache.get((document_path, page_index, mode))


def set_cached(document_path: str, page_index: int, mode: str, value: str) -> None:
    _cache[(document_path, page_index, mode)] = value


def clear_cache() -> None:
    _cache.clear()
