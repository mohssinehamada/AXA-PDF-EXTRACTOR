## AXA PDF Extractor – Architecture & Code Walkthrough

This document explains how the project is structured, how data flows through the system, and where to extend or modify functionality.

### High-level Goals
- Config-driven extraction of key:value fields from PDFs
- Prefer text extraction; fall back to OCR for low-text pages
- Confidence scoring by strategy; capture spans for highlighting
- Persist results in SQLite; export JSON/CSV/Enriched JSON
- Streamlit UI for end-to-end flow; minimal FastAPI backend
- Readable, testable code; easy to extend

---

## Repository Layout

- `app/`
  - `main_streamlit.py`: Streamlit UI (upload, extract, display, save and export)
  - `api.py`: Minimal FastAPI endpoints for extraction and exports
  - `config/default_fields.yaml`: Configurable fields and strategies
  - `extractors/`
    - `base.py`: Extractor interface
    - `regex_extractor.py`: Regex extraction using named group `(?P<val>...)`
    - `keyword_window.py`: Keyword proximity extraction
    - `table_extractor.py`: Simple table cell lookup
    - `ocr.py`: OCR helpers (pdf2image + pytesseract)
    - `__init__.py`: Strategy registry and `run_strategies`
  - `io/`
    - `pdf_reader.py`: Page text/tables extraction with OCR fallback; parallel + cached
    - `storage.py`: Persistence and export (JSON/CSV/Enriched JSON)
    - `cache.py`: In-memory cache (process lifetime)
    - `disk_cache.py`: Disk cache keyed by document hash and page index
  - `models/`
    - `db.py`: SQLAlchemy models, DB init, and versioned schema upgrades
    - `schemas.py`: Pydantic models (ExtractionResult, EnrichedExport, etc.)
- `tests/`: Unit and end-to-end tests; synthetic PDFs generated at runtime
- `requirements.txt`, `Dockerfile`, `README.md`

---

## Data Flow (UI path)
1. User uploads one or more PDFs in `app/main_streamlit.py`.
2. UI loads field config from `app/config/default_fields.yaml` (Streamlit cache).
3. For each PDF:
   - Page content is read by `read_pdf_with_ocr_fallback` (text+tables with pdfplumber; OCR via pdf2image+pytesseract as needed). The reader:
     - Computes a document hash (sha256).
     - Uses disk cache (`data/cache/<hash>/<mode>/<page>.txt`) for text/OCR results and a small in-memory cache for page images.
     - Runs page extraction in parallel (ThreadPoolExecutor) to improve throughput on multi-page documents.
   - `run_strategies` attempts field strategies in order for each page:
     - `regex`: Searches page text with a compiled pattern; expects named group `val` when possible. Records confidence ~0.9 (or ~0.85 if OCR text) and span `(start,end)` for highlights.
     - `keyword_window`: Finds keywords and returns a nearby snippet; confidence ~0.7 (or ~0.65 if OCR text).
     - `table_lookup`: If tables are present, finds the next cell after a keyword cell; confidence ~0.8.
   - Per-field results across pages are aggregated to keep the highest-confidence match.
4. UI displays extracted fields with progress bars (confidence) and shows raw per-page text previews.
5. Saving & exports:
   - `save_run` persists a `Document` (with metadata: `sha256`, `pages`, `processed_at`, `runtime_ms`) and one `Extraction` per extracted field (including `method` and `span_*`).
   - `export_json` and `export_csv` produce simple exports.
   - `export_enriched` produces a rich JSON payload with field normalization and basic validation.

---

## Extraction Strategies

All extractors implement `BaseExtractor.extract(...) -> Optional[ExtractionResult]`.

- `regex_extractor.RegexExtractor`
  - Config: `{ type: "regex", pattern: "...(?P<val>...)...", ignore_case: true }`
  - Computes and returns `span` using the named group if present, otherwise the full match.
  - Confidence: 0.90 (text) or 0.85 (OCR text).

- `keyword_window.KeywordWindowExtractor`
  - Config: `{ type: "keyword_window", keywords: ["..."], window: 50 }`
  - Returns a nearby snippet of text after a found keyword.
  - Confidence: 0.70 (text) or 0.65 (OCR text).

- `table_extractor.TableExtractor`
  - Config: `{ type: "table_lookup", keywords: ["branch", "office"] }`
  - If a keyword appears in a cell, value is the next cell.
  - Confidence: 0.80.

`run_strategies` tries strategies in order and returns on the first hit.

---

## OCR Fallback

- Heuristic: If text density `(len(clean_text)/page_area)` < threshold or empty text, the reader converts the page to an image and performs Tesseract OCR.
- `app/extractors/ocr.py`
  - `page_to_image(pdf_path, page_index)`: via pdf2image
  - `ocr_image_to_text(image, lang=...)`: via pytesseract
- OCR text is cached on disk per `(doc_hash, page)`.

---

## Confidence and Spans

- Each extractor returns a `confidence` in `[0,1]` and a `source` (e.g., `regex`, `ocr_keyword`).
- Regex records character `span` `(start, end)` for the matched text. This enables textual highlighting in UI or API clients.
- The UI visualizes confidence via progress bars.

---

## Persistence

- SQLite via SQLAlchemy models in `app/models/db.py`:
  - `documents(id, filename, uploaded_at, processed_at, ocr_used, status, sha256, pages, runtime_ms, config_name, config_version)`
  - `extractions(id, document_id, field, value, confidence, page_no, method, span_start, span_end)`
  - `configs(id, name, created_at, json_blob)`
- Initialization & migrations:
  - On start, `init_db()` creates tables and applies **versioned upgrades** using a simple `meta` table with `schema_version`.
  - Upgrades are in-place ALTER TABLEs (SQLite-friendly) for newly added columns.

---

## Schemas (Pydantic)

`app/models/schemas.py` defines typed models used across the app:
- `ExtractionResult`: field, value, confidence, page, source, optional span
- `EnrichedField`: value, normalized, validation, confidence, page, method, span
- `EnrichedExport`: document metadata + per-field details + warnings/errors

These models make exports and internal data exchange explicit and validated.

---

## Exports

`app/io/storage.py` provides:
- `export_json(document_id)`: Simple `{ document_id, filename, fields: {k:v} }`
- `export_csv(document_id)`: Tabular export of field/value/confidence/page
- `export_enriched(document_id)`: Detailed payload containing:
  - `run_id` (timestamp + id), normalized values, validation (e.g., claim type enum), spans, method, confidence, metadata (`sha256`, `pages`, `processed_at`, `runtime_ms`) and config info.

Normalization and validation hooks:
- `_normalize_field(name, value)` – e.g., titlecase names, uppercase claim types
- `_validate_field(name, value)` – e.g., enum validation for `claim_type`

---

## Streamlit UI

`app/main_streamlit.py`:
- Sidebar: upload PDFs, toggle OCR, default config loader
- Main view: extracted fields with confidence bars, expandable per-page text
- Actions: `Save to DB`, `Download JSON`, `Download CSV`, `Download Enriched JSON`
- History: recent documents from the DB
- Logging: errors surface in the UI; stacktraces are logged with context

Implementation details:
- Ensures project root on `sys.path` when executed with `streamlit run`
- Caches loaded config with `@st.cache_data`
- Measures runtime ms and includes metadata in saved runs/exports

---

## FastAPI Backend (Optional)

`app/api.py` exposes:
- `POST /extract/enriched`: Accepts a PDF upload, runs extraction using default config, persists a run, and returns the enriched JSON export.
- `GET /exports/enriched/{document_id}`: Returns enriched export for a saved run.

Run locally:
```
uvicorn app.api:app --reload
```

---

## Caching & Performance

- In-memory cache (`app/io/cache.py`) stores page images within a process.
- Disk cache (`app/io/disk_cache.py`) stores text and OCR per `(sha256, page, mode)` for fast re-runs.
- Page processing is parallelized using a thread pool (benefits I/O + C-bindings of OCR libs). `max_workers` is conservative to avoid high CPU load.

---

## Error Handling & Logging

- All I/O and OCR operations are wrapped with exception handling and structured logs: `logger.exception(..., extra={ 'pdf_path': ..., 'page': ... })`.
- The UI displays non-fatal errors per page; failures don’t crash the whole run.
- Export endpoints raise HTTP 4xx/5xx on error with clear messages.

---

## Testing

- `pytest` unit tests:
  - `tests/test_extractors.py`: regex and keyword window extractor behavior
  - `tests/test_pdf_reader.py`: text extraction and mocked OCR path
  - `tests/test_end_to_end.py`: end-to-end run on a generated PDF with known fields
- `tests/conftest.py`: creates small synthetic PDFs using `reportlab` so the suite is self-contained

Run:
```
pytest -q
```

---

## Configuration

- Default fields in `app/config/default_fields.yaml` define strategy chains per field.
- Environment variables via `.env` (example in `.env.example`):
  - `DATABASE_URL` – path to SQLite DB
  - `OCRTESSERACT_LANG` – language for Tesseract
  - `OCR_TEXT_DENSITY_THRESHOLD` – threshold to trigger OCR fallback
  - `AXA_CACHE_DIR` – disk cache base directory

---

## Extending the System

- Add a new extractor:
  1. Implement `BaseExtractor` in `app/extractors/<new>.py`
  2. Register it in `app/extractors/__init__.py` registry
  3. Reference it in YAML as the next strategy for a field

- Add new fields:
  - Edit `app/config/default_fields.yaml` with regex/keyword/window/table strategies

- Add validation rules:
  - Extend `_normalize_field` and `_validate_field` in `app/io/storage.py`

- Persistence changes:
  - Bump `SCHEMA_VERSION` in `app/models/db.py` and add new ALTER statements in the migrator section

---

## Security & Privacy Notes
- PDFs and extracted values stay local by default.
- The `data/app.db` and `data/cache` are ignored by Git.
- Consider masking PII in logs and exports when needed.
- For production, rotate and protect the DB, consider using a server DB with proper access controls.

---

## Deployment Notes
- Docker image installs system dependencies (poppler, tesseract) and Python requirements.
- For best OCR performance, provision CPU-friendly instances and consider pre-warming caches.
- Optionally run the FastAPI backend and host Streamlit separately.

---

## Known Trade-offs / Next Steps
- SQLite in-place migrations are best-effort; for production, switch to Alembic.
- OCR confidence is heuristic; could be calibrated using real-world validation sets.
- Keyword window returns a snippet; you can add post-processors to parse a more exact value (e.g., after `:`).
- Consider multi-language OCR and language-specific token normalization.

---

## Validation & Correlation IDs (Added)

- Input validation lives in `app/utils.py`:
  - `validate_upload(filename, content)` enforces MIME = PDF and `MAX_UPLOAD_MB` (default 25MB)
  - Used in Streamlit (`app/main_streamlit.py`) and FastAPI (`app/api.py`) before processing
- Correlation IDs:
  - `new_correlation_id()` generates a short id per upload to correlate logs across modules
  - UI/API log `processing_start` and `processing_done` with `corr`, `file`, `ocr`, `runtime_ms`

## CI & Code Quality (Added)

- GitHub Actions workflow: `.github/workflows/ci.yml`
  - Installs Poppler/Tesseract, Python deps
  - Lint: `ruff`
  - Type-check: `mypy`
  - Tests: `pytest -q`
- Local configs: `pyproject.toml` (ruff + mypy)

## Configuration Additions (Updated)

In addition to variables listed earlier, the app supports:
- `AXA_CACHE_DIR` – disk cache root (default `data/cache`)
- `MAX_UPLOAD_MB` – maximum upload size (default `25`)
- `LOG_LEVEL` – logging level (default `INFO`)

These are consumed by the UI/API and I/O layers to enforce validation and control observability and caching.
