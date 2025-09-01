from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class Span(BaseModel):
    start: int
    end: int


class ExtractionResult(BaseModel):
    field: str
    value: str
    confidence: float = Field(ge=0.0, le=1.0)
    page_no: Optional[int] = None
    source: Literal["regex", "keyword", "table", "ocr_regex", "ocr_keyword", "ocr_table"]
    span: Optional[Span] = None


class DocumentRecord(BaseModel):
    id: int
    filename: str
    uploaded_at: datetime
    ocr_used: bool
    status: str


class ConfigRecord(BaseModel):
    id: int
    name: str
    created_at: datetime
    json_blob: str


class PageContent(BaseModel):
    page_no: int
    text: str
    used_ocr: bool = False


class ExtractionRun(BaseModel):
    document: DocumentRecord
    results: list[ExtractionResult]
    pages: list[PageContent]
    issues: list[str] = []


class ExportJSON(BaseModel):
    document_id: int
    filename: str
    fields: dict[str, Any]


class EnrichedField(BaseModel):
    value: str
    normalized: Optional[str] = None
    confidence: float
    page: Optional[int] = None
    method: Optional[str] = None
    span: Optional[Span] = None
    validation: Optional[dict[str, Any]] = None


class EnrichedDocumentMeta(BaseModel):
    id: int
    filename: str
    sha256: Optional[str]
    pages: Optional[int]
    uploaded_at: datetime
    processed_at: datetime
    runtime_ms: Optional[int]
    ocr_used: bool
    config: Optional[dict[str, Any]]


class EnrichedExport(BaseModel):
    run_id: str
    document: EnrichedDocumentMeta
    fields: dict[str, EnrichedField]
    warnings: list[str] = []
    errors: list[str] = []
