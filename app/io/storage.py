from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Iterable, List

from sqlalchemy import select

from app.models.db import Document, Extraction, get_session, init_db
from app.models.schemas import EnrichedDocumentMeta, EnrichedExport, EnrichedField, ExtractionResult

logger = logging.getLogger(__name__)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_field(name: str, value: str) -> str:
    v = (value or "").strip()
    if name in {"customer_name", "branch_name"}:
        return v.title()
    if name == "claim_type":
        return v.upper()
    return v


def _validate_field(name: str, value: str) -> dict:
    out: dict = {}
    if name == "claim_type":
        enum = {"ACCIDENT", "THEFT", "FIRE", "OTHER"}
        out["enum_ok"] = value.upper() in enum
    return out


def save_run(filename: str, results: Iterable[ExtractionResult], ocr_used: bool, *,
             file_bytes: bytes | None = None,
             pages: int | None = None,
             runtime_ms: int | None = None,
             config_name: str | None = "default_fields",
             config_version: str | None = "1.0.0",
             processed_at: datetime | None = None,
             ) -> int:
    init_db()
    with get_session() as session:
        doc = Document(
            filename=filename,
            ocr_used=ocr_used,
            status="completed",
            processed_at=(processed_at or datetime.now(timezone.utc)),
            sha256=_sha256_bytes(file_bytes) if file_bytes is not None else None,
            pages=pages,
            runtime_ms=runtime_ms,
            config_name=config_name,
            config_version=config_version,
        )
        session.add(doc)
        session.flush()
        for r in results:
            session.add(
                Extraction(
                    document_id=doc.id,
                    field=r.field,
                    value=r.value,
                    confidence=r.confidence,
                    page_no=r.page_no,
                    method=r.source,
                    span_start=(r.span.start if r.span else None),
                    span_end=(r.span.end if r.span else None),
                )
            )
        session.flush()
        return doc.id


def get_history(limit: int = 50) -> List[dict]:
    init_db()
    with get_session() as session:
        docs = session.scalars(select(Document).order_by(Document.uploaded_at.desc()).limit(limit)).all()
        return [
            {
                "id": d.id,
                "filename": d.filename,
                "uploaded_at": d.uploaded_at,
                "ocr_used": d.ocr_used,
                "status": d.status,
            }
            for d in docs
        ]


def export_json(document_id: int) -> str:
    init_db()
    with get_session() as session:
        doc = session.get(Document, document_id)
        if not doc:
            raise ValueError("Document not found")
        exts = session.scalars(select(Extraction).where(Extraction.document_id == document_id)).all()
        fields: Dict[str, str] = {}
        for e in exts:
            fields[e.field] = e.value
        payload = {
            "document_id": document_id,
            "filename": doc.filename,
            "fields": fields,
        }
        return json.dumps(payload, indent=2)


def export_csv(document_id: int) -> str:
    init_db()
    with get_session() as session:
        exts = session.scalars(select(Extraction).where(Extraction.document_id == document_id).order_by(Extraction.field)).all()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["field", "value", "confidence", "page_no"])
        for e in exts:
            writer.writerow([e.field, e.value, f"{e.confidence:.2f}", e.page_no or ""])
        return output.getvalue()


def export_enriched(document_id: int) -> str:
    init_db()
    with get_session() as session:
        doc = session.get(Document, document_id)
        if not doc:
            raise ValueError("Document not found")
        exts = session.scalars(select(Extraction).where(Extraction.document_id == document_id)).all()
        fields: Dict[str, EnrichedField] = {}
        for e in exts:
            normalized = _normalize_field(e.field, e.value)
            validation = _validate_field(e.field, normalized)
            fields[e.field] = EnrichedField(
                value=e.value,
                normalized=normalized,
                confidence=e.confidence,
                page=e.page_no,
                method=e.method,
                span=(None if e.span_start is None or e.span_end is None else {"start": e.span_start, "end": e.span_end}),
                validation=validation or None,
            )
        meta = EnrichedDocumentMeta(
            id=doc.id,
            filename=doc.filename,
            sha256=doc.sha256,
            pages=doc.pages,
            uploaded_at=doc.uploaded_at,
            processed_at=doc.processed_at,
            runtime_ms=doc.runtime_ms,
            ocr_used=doc.ocr_used,
            config={"name": doc.config_name, "version": doc.config_version} if doc.config_name else None,
        )
        enriched = EnrichedExport(
            run_id=f"{doc.processed_at.isoformat()}-{doc.id}",
            document=meta,
            fields=fields,  # type: ignore[arg-type]
            warnings=[],
            errors=[],
        )
        return enriched.model_dump_json(indent=2)
