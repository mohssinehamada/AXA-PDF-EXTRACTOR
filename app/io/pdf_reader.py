from __future__ import annotations

import concurrent.futures
import logging
import os
from dataclasses import dataclass
from typing import List, Optional

import pdfplumber
from dotenv import load_dotenv
from PIL import Image

from app.io import cache
from app.io.disk_cache import file_sha256, get as dget, set as dset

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
    words: Optional[list[dict]]


def _text_density(text: str, width: float, height: float) -> float:
    if width <= 0 or height <= 0:
        return 0.0
    area = width * height
    if area <= 0:
        return 0.0
    clean = (text or "").strip()
    return len(clean) / area


def _process_page(args):
    pdf_path, doc_hash, idx, enable_ocr, density_threshold = args
    text = dget(doc_hash, idx, "text")
    image = None
    tables: list[list[list[str]]] | None = None
    words: list[dict] | None = None
    used_ocr = False
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[idx]
            if text is None:
                try:
                    text = page.extract_text() or ""
                except Exception as e:
                    logger.exception("Failed to extract text with pdfplumber", extra={"pdf_path": pdf_path, "page": idx, "error": str(e)})
                    text = ""
                dset(doc_hash, idx, "text", text)

            width, height = page.width or 0, page.height or 0
            density = _text_density(text, width, height)

            try:
                tables_raw = page.extract_tables() or []
                tables = [[[cell or "" for cell in row] for row in table] for table in tables_raw]
            except Exception:
                tables = None

            try:
                words = page.extract_words(use_text_flow=True) or []
            except Exception:
                words = None

            if enable_ocr and (density < density_threshold or len(text.strip()) == 0):
                from app.extractors.ocr import page_to_image as _page_to_image, ocr_image_to_text as _ocr_image_to_text
                image = cache.get_cached(pdf_path, idx, "image")  # type: ignore[assignment]
                if image is None:
                    image = _page_to_image(pdf_path, idx)
                    if image is not None:
                        cache.set_cached(pdf_path, idx, "image", image)  # type: ignore[arg-type]
                if image is not None:
                    ocr_text = dget(doc_hash, idx, "ocr_text")
                    if ocr_text is None:
                        ocr_text = _ocr_image_to_text(image)
                        dset(doc_hash, idx, "ocr_text", ocr_text)
                    if ocr_text:
                        text = ocr_text
                        used_ocr = True
    except Exception as e:
        logger.exception("Failed to open or process PDF page", extra={"pdf_path": pdf_path, "page": idx, "error": str(e)})
        text = text or ""
    return PageData(page_no=idx + 1, text=text or "", used_ocr=used_ocr, image=image, tables=tables, words=words)


def read_pdf_with_ocr_fallback(pdf_path: str, enable_ocr: bool = True, density_threshold: float = DEFAULT_TEXT_DENSITY_THRESHOLD) -> List[PageData]:
    doc_hash = file_sha256(pdf_path)
    results: List[PageData] = []

    # We parallelize page work to speed up OCR-heavy docs
    try:
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 2)) as ex:
            futures = [ex.submit(_process_page, (pdf_path, doc_hash, idx, enable_ocr, density_threshold)) for idx in range(total_pages)]
            for fut in concurrent.futures.as_completed(futures):
                results.append(fut.result())
        # Preserve page order
        results.sort(key=lambda p: p.page_no)
    except Exception as e:
        logger.exception("Failed to open PDF", extra={"pdf_path": pdf_path, "error": str(e)})

    return results
