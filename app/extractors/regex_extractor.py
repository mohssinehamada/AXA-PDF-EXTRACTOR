from __future__ import annotations

import re
from typing import Any, Optional

from app.models.schemas import ExtractionResult, Span
from .base import BaseExtractor


class RegexExtractor(BaseExtractor):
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
        pattern = field_cfg.get("pattern")
        flags = 0
        if field_cfg.get("ignore_case", True):
            flags |= re.IGNORECASE
        if not pattern:
            return None
        try:
            match = re.search(pattern, page_text or "", flags)
        except re.error:
            return None
        if not match:
            return None
        value = match.groupdict().get("val") or match.group(0)
        start, end = match.span("val") if "val" in match.groupdict() else match.span(0)
        confidence = 0.85 if is_ocr else 0.9
        source = "ocr_regex" if is_ocr else "regex"
        return ExtractionResult(
            field=field_name,
            value=value.strip(),
            confidence=confidence,
            page_no=None,
            source=source,
            span=Span(start=start, end=end),
        )
