from __future__ import annotations

import logging
import os
from typing import Optional

from dotenv import load_dotenv
from pdf2image import convert_from_path
from PIL import Image
import pytesseract

load_dotenv()
logger = logging.getLogger(__name__)


def page_to_image(pdf_path: str, page_index_zero_based: int, dpi: int = 200) -> Optional[Image.Image]:
    try:
        images = convert_from_path(pdf_path, dpi=dpi, first_page=page_index_zero_based + 1, last_page=page_index_zero_based + 1)
        if images:
            return images[0]
    except Exception as e:
        logger.exception("Failed to convert PDF page to image", extra={"pdf_path": pdf_path, "page": page_index_zero_based, "error": str(e)})
    return None


def ocr_image_to_text(image: Image.Image, lang: Optional[str] = None) -> str:
    language = lang or os.getenv("OCRTESSERACT_LANG", "eng")
    try:
        return pytesseract.image_to_string(image, lang=language) or ""
    except Exception as e:
        logger.exception("Failed OCR", extra={"error": str(e)})
        return ""
