from __future__ import annotations

from typing import Any, Optional

from app.models.schemas import ExtractionResult
from .base import BaseExtractor


class TableExtractor(BaseExtractor):
    def extract(
        self,
        *,
        field_name: str,
        field_cfg: dict[str, Any],
        page_text: str,
        page_image=None,
        page_tables: Optional[list[list[list[str]]]] = None,
        is_ocr: bool = False,
    ) -> Optional[ExtractionResult]:
        if not page_tables:
            return None
        keywords = [k.lower() for k in field_cfg.get("keywords", [])]
        for table in page_tables:
            for row in table:
                low_row = [c.lower() for c in row]
                for i, cell in enumerate(low_row):
                    if any(kw in cell for kw in keywords):
                        # Return next cell if exists
                        if i + 1 < len(row):
                            value = row[i + 1].strip()
                            source = "ocr_table" if is_ocr else "table"
                            return ExtractionResult(field=field_name, value=value, confidence=0.8, page_no=None, source=source)
        return None
