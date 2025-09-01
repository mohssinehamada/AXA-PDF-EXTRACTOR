from __future__ import annotations

from typing import Any, Optional

from app.models.schemas import ExtractionResult
from .base import BaseExtractor


class KeywordWindowExtractor(BaseExtractor):
    def extract(
        self,
        *,
        field_name: str,
        field_cfg: dict[str, Any],
        page_text: str,
        page_image=None,
        page_tables=None,
        is_ocr: bool = False,
    ) -> Optional[ExtractionResult]:
        keywords = field_cfg.get("keywords", [])
        window = int(field_cfg.get("window", 50))
        if not page_text:
            return None
        low_text = page_text.lower()
        for kw in keywords:
            idx = low_text.find(kw.lower())
            if idx != -1:
                start = max(0, idx)
                end = min(len(page_text), idx + len(kw) + window)
                snippet = page_text[start:end].split("\n", 1)[0].strip()
                confidence = 0.65 if is_ocr else 0.7
                source = "ocr_keyword" if is_ocr else "keyword"
                return ExtractionResult(field=field_name, value=snippet, confidence=confidence, page_no=None, source=source)
        return None
