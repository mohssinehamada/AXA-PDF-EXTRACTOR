from __future__ import annotations

import io
import os
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.io.pdf_reader import read_pdf_with_ocr_fallback
from app.extractors import run_strategies
from app.io.storage import export_enriched, save_run
from app.utils import new_correlation_id, validate_upload

app = FastAPI(title="AXA PDF Extractor API")


@app.post("/extract/enriched")
async def extract_enriched(file: UploadFile = File(...)):
    corr = new_correlation_id()
    try:
        data = await file.read()
        validate_upload(file.filename, data)
        tmp_path = f"/tmp/api_{file.filename}"
        with open(tmp_path, "wb") as f:
            f.write(data)
        pages = read_pdf_with_ocr_fallback(tmp_path, enable_ocr=True)
        # For simplicity, use default config embedded in UI; here we rely on regex/keyword_window being present
        from app.main_streamlit import load_default_config

        config = load_default_config()
        results = []
        for p in pages:
            for field_name, field_cfg in config.items():
                res = run_strategies(field_name, field_cfg.get("strategies", []), p.text, p.image, p.tables, is_ocr=p.used_ocr)
                if res:
                    results.append(res)
        doc_id = save_run(
            file.filename,
            results,
            any(p.used_ocr for p in pages),
            file_bytes=data,
            pages=len(pages),
            runtime_ms=None,
            processed_at=datetime.now(timezone.utc),
        )
        enriched = export_enriched(doc_id)
        return JSONResponse(content=enriched)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"{e} (corr={corr})")


@app.get("/exports/enriched/{document_id}")
async def get_enriched(document_id: int):
    try:
        return JSONResponse(content=export_enriched(document_id))
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))
