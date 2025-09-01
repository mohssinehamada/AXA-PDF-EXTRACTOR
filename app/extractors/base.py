from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from PIL.Image import Image

from app.models.schemas import ExtractionResult


class BaseExtractor(ABC):
    @abstractmethod
    def extract(
        self,
        *,
        field_name: str,
        field_cfg: dict[str, Any],
        page_text: str,
        page_image: Optional[Image] = None,
        page_tables: Optional[list[list[list[str]]]] = None,
        is_ocr: bool = False,
    ) -> Optional[ExtractionResult]:
        raise NotImplementedError
