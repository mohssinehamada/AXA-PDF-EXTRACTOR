from __future__ import annotations

import io
import json
import logging
import os
import sys
import time
from datetime import datetime
from typing import Any, Dict, List

# Ensure project root is on sys.path when running via `streamlit run app/main_streamlit.py`
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import streamlit as st
import yaml
from dotenv import load_dotenv

from app.extractors import run_strategies
from app.io.pdf_reader import read_pdf_with_ocr_fallback
from app.io.storage import export_csv, export_enriched, export_json, get_history, save_run
from app.models.schemas import ExtractionResult
from app.utils import new_correlation_id, validate_upload
from PIL import Image, ImageDraw

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

st.set_page_config(page_title="AXA PDF Extractor", layout="wide")


@st.cache_data(show_spinner=False)
def load_default_config() -> Dict[str, Any]:
    cfg_path = os.path.join(os.path.dirname(__file__), "config", "default_fields.yaml")
    with open(cfg_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def draw_highlight_on_image(image: Image.Image, text: str, span: tuple[int, int] | None, words: list[dict] | None) -> Image.Image:
    if image is None or span is None or not words:
        return image
    start, end = span
    boxes: list[tuple[float, float, float, float]] = []
    running = 0
    for w in words:
        wtxt = w.get("text", "")
        wlen = len(wtxt)
        wstart, wend = running, running + wlen
        running = wend + 1  # approximate a space separator
        if wend < start or wstart > end:
            continue
        x0, top, x1, bottom = w.get("x0"), w.get("top"), w.get("x1"), w.get("bottom")
        if None not in (x0, top, x1, bottom):
            boxes.append((x0, top, x1, bottom))
    if not boxes:
        return image
    draw = ImageDraw.Draw(image)
    for (x0, y0, x1, y1) in boxes:
        draw.rectangle([(x0, y0), (x1, y1)], outline=(255, 215, 0), width=3)
    return image


def extract_from_pdf_bytes(data: bytes, config: Dict[str, Any], enable_ocr: bool) -> tuple[list[ExtractionResult], list[dict[str, Any]], bool, list[str], int]:
    tmp_path = f"/tmp/upload_{datetime.utcnow().timestamp()}.pdf"
    with open(tmp_path, "wb") as f:
        f.write(data)

    start_ts = time.time()
    pages = read_pdf_with_ocr_fallback(tmp_path, enable_ocr=enable_ocr)
    runtime_ms = int((time.time() - start_ts) * 1000)

    ocr_used_any = any(p.used_ocr for p in pages)
    issues: list[str] = []

    results: list[ExtractionResult] = []
    page_debug: list[dict[str, Any]] = []
    for p in pages:
        page_debug.append({"page": p.page_no, "used_ocr": p.used_ocr, "text_preview": (p.text or "")[:400]})
        for field_name, field_cfg in config.items():
            strategies = field_cfg.get("strategies", [])
            # Try text first
            res = run_strategies(
                field_name=field_name,
                strategies=strategies,
                page_text=p.text,
                page_image=p.image,
                page_tables=p.tables,
                is_ocr=False,
            )
            if res is None and p.used_ocr:
                # If OCR was used for the page, try classifying as OCR result for confidence
                res = run_strategies(
                    field_name=field_name,
                    strategies=strategies,
                    page_text=p.text,
                    page_image=p.image,
                    page_tables=p.tables,
                    is_ocr=True,
                )
            if res is not None:
                results.append(res)

    # De-duplicate by field keeping highest confidence
    best_by_field: dict[str, ExtractionResult] = {}
    for r in results:
        prev = best_by_field.get(r.field)
        if prev is None or r.confidence > prev.confidence:
            best_by_field[r.field] = r

    return list(best_by_field.values()), page_debug, ocr_used_any, issues, runtime_ms


# Sidebar
st.sidebar.header("Controls")
config = load_default_config()
ocr_toggle = st.sidebar.checkbox("Enable OCR fallback", value=True)

uploaded_files = st.sidebar.file_uploader("Upload PDF(s)", type=["pdf"], accept_multiple_files=True)

# Main
st.title("AXA PDF Forms Data Extractor")

col1, col2 = st.columns([2, 1])

with col1:
    if uploaded_files:
        for up in uploaded_files:
            st.subheader(f"File: {up.name}")
            try:
                data = up.read()
                # Validate upload
                validate_upload(up.name, data)
                corr = new_correlation_id()
                logger.info("processing_start", extra={"file": up.name, "corr": corr})

                results, debug_pages, ocr_used, issues, runtime_ms = extract_from_pdf_bytes(data, config, enable_ocr=ocr_toggle)
                logger.info("processing_done", extra={"file": up.name, "corr": corr, "ocr": ocr_used, "runtime_ms": runtime_ms})

                st.write("Extraction Results:")
                for r in results:
                    st.write(f"- {r.field}: {r.value}")
                    st.progress(r.confidence)
                if issues:
                    st.warning("Issues & Logs:")
                    for i in issues:
                        st.code(i)

                with st.expander("Raw text per page"):
                    for i, pg in enumerate(debug_pages):
                        st.markdown(f"**Page {pg['page']}** - OCR: {pg['used_ocr']}")
                        st.text(pg["text_preview"])  # show preview to keep UI fast

                # Optional: Show highlights per page (best-effort)
                with st.expander("Highlights (best-effort)"):
                    try:
                        tmp_high = f"/tmp/highlight_{datetime.utcnow().timestamp()}.pdf"
                        with open(tmp_high, "wb") as f:
                            f.write(data)
                        pages = read_pdf_with_ocr_fallback(tmp_high, enable_ocr=ocr_toggle)
                        field_to_span = {r.field: (r.span.start, r.span.end) if getattr(r, "span", None) else None for r in results}
                        for p in pages:
                            img = p.image
                            if img is None:
                                continue
                            for r in results:
                                img = draw_highlight_on_image(img, p.text, field_to_span.get(r.field), p.words)
                            st.image(img, caption=f"Page {p.page_no}")
                    except Exception:
                        st.caption("Highlight preview not available for this file.")

                # Save & export
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    if st.button(f"Save to DB: {up.name}"):
                        doc_id = save_run(
                            up.name,
                            results,
                            ocr_used,
                            file_bytes=data,
                            pages=len(debug_pages),
                            runtime_ms=runtime_ms,
                            config_name="default_fields",
                            config_version="1.0.0",
                            processed_at=datetime.utcnow(),
                        )
                        st.success(f"Saved with document_id={doc_id}")
                with c2:
                    if st.button(f"Download JSON: {up.name}"):
                        doc_id = save_run(
                            up.name,
                            results,
                            ocr_used,
                            file_bytes=data,
                            pages=len(debug_pages),
                            runtime_ms=runtime_ms,
                            config_name="default_fields",
                            config_version="1.0.0",
                            processed_at=datetime.utcnow(),
                        )
                        payload = export_json(doc_id)
                        st.download_button(
                            "Download JSON", data=payload, file_name=f"{up.name}.json", mime="application/json"
                        )
                with c3:
                    if st.button(f"Download CSV: {up.name}"):
                        doc_id = save_run(
                            up.name,
                            results,
                            ocr_used,
                            file_bytes=data,
                            pages=len(debug_pages),
                            runtime_ms=runtime_ms,
                            config_name="default_fields",
                            config_version="1.0.0",
                            processed_at=datetime.utcnow(),
                        )
                        csv_str = export_csv(doc_id)
                        st.download_button("Download CSV", data=csv_str, file_name=f"{up.name}.csv", mime="text/csv")
                with c4:
                    if st.button(f"Download Enriched JSON: {up.name}"):
                        doc_id = save_run(
                            up.name,
                            results,
                            ocr_used,
                            file_bytes=data,
                            pages=len(debug_pages),
                            runtime_ms=runtime_ms,
                            config_name="default_fields",
                            config_version="1.0.0",
                            processed_at=datetime.utcnow(),
                        )
                        enriched = export_enriched(doc_id)
                        st.download_button(
                            "Download Enriched JSON",
                            data=enriched,
                            file_name=f"{up.name}.enriched.json",
                            mime="application/json",
                        )

            except Exception as e:
                st.error(f"Error processing {up.name}: {e}")
                logger.exception("UI processing error", extra={"file": up.name})
    else:
        st.info("Upload one or more PDF files to begin.")

with col2:
    st.subheader("History")
    try:
        history = get_history(limit=50)
        if history:
            for h in history:
                st.caption(f"{h['id']} • {h['filename']} • {h['uploaded_at']} • OCR={h['ocr_used']}")
        else:
            st.write("No history yet.")
    except Exception:
        st.write("Database not initialized yet.")
