from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from .base import BaseExtractor
from .keyword_window import KeywordWindowExtractor
from .regex_extractor import RegexExtractor
from .table_extractor import TableExtractor

EXTRACTOR_REGISTRY: dict[str, type[BaseExtractor]] = {
    "regex": RegexExtractor,
    "keyword_window": KeywordWindowExtractor,
    "table_lookup": TableExtractor,
}


def run_strategies(
    field_name: str,
    strategies: Iterable[Dict[str, Any]],
    page_text: str,
    page_image=None,
    page_tables: Optional[list[list[list[str]]]] = None,
    is_ocr: bool = False,
):
    for strat in strategies:
        strat_type = strat.get("type")
        extractor_cls = EXTRACTOR_REGISTRY.get(strat_type)
        if extractor_cls is None:
            continue
        extractor = extractor_cls()
        result = extractor.extract(
            field_name=field_name,
            field_cfg=strat,
            page_text=page_text,
            page_image=page_image,
            page_tables=page_tables,
            is_ocr=is_ocr,
        )
        if result is not None:
            return result
    return None
