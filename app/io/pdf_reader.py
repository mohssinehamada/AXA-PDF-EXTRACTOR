from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass
from typing import List, Optional

import pdfplumber
from dotenv import load_dotenv
from PIL import Image

from app.io import cache

load_dotenv()
logger = logging.getLogger(__name__)

DEFAULT_TEXT_DENSITY_THRESHOLD = float(os.getenv("OCR_TEXT_DENSITY_THRESHOLD", "0.0005"))


@dataclass
class PageData:
    page_no: int
    text: str
    used_ocr: bool
    image: Optional[Image.Image]
    tables: Optional[list[list[list[str]]]]


def _text_density(text: str, width: float, height: float) -> float:
    if width <= 0 or height <= 0:
        return 0.0
    area = width * height
    if area <= 0:
        return 0.0
    clean = (text or "").strip()
    return len(clean) / area


def read_pdf_with_ocr_fallback(pdf_path: str, enable_ocr: bool = True, density_threshold: float = DEFAULT_TEXT_DENSITY_THRESHOLD) -> List[PageData]:
    results: List[PageData] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for idx, page in enumerate(pdf.pages):
                text = cache.get_cached(pdf_path, idx, "text")
                if text is None:
                    try:
                        text = page.extract_text() or ""
                    except Exception as e:
                        logger.exception("Failed to extract text with pdfplumber", extra={"pdf_path": pdf_path, "page": idx, "error": str(e)})
                        text = ""
                    cache.set_cached(pdf_path, idx, "text", text)

                width, height = page.width or 0, page.height or 0
                density = _text_density(text, width, height)
                used_ocr = False
                page_image: Optional[Image.Image] = None

                # Tables
                tables: list[list[list[str]]] | None = None
                try:
                    tables_raw = page.extract_tables() or []
                    tables = [[[cell or "" for cell in row] for row in table] for table in tables_raw]
                except Exception:
                    tables = None

                if enable_ocr and (density < density_threshold or len(text.strip()) == 0):
                    # Import via module path to allow tests to patch app.extractors.ocr.page_to_image
                    from app.extractors.ocr import page_to_image as _page_to_image, ocr_image_to_text as _ocr_image_to_text

                    page_image = cache.get_cached(pdf_path, idx, "image")  # type: ignore[assignment]
                    if page_image is None:
                        page_image = _page_to_image(pdf_path, idx)
                        if page_image is not None:
                            cache.set_cached(pdf_path, idx, "image", page_image)  # type: ignore[arg-type]
                    if page_image is not None:
                        ocr_text = cache.get_cached(pdf_path, idx, "ocr_text")
                        if ocr_text is None:
                            ocr_text = _ocr_image_to_text(page_image)
                            cache.set_cached(pdf_path, idx, "ocr_text", ocr_text)
                        if ocr_text:
                            text = ocr_text
                            used_ocr = True

                results.append(PageData(page_no=idx + 1, text=text, used_ocr=used_ocr, image=page_image, tables=tables))
    except Exception as e:
        logger.exception("Failed to open PDF", extra={"pdf_path": pdf_path, "error": str(e)})
    return results
