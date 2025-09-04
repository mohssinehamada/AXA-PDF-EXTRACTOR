# AXA PDF Forms Data Extractor (MVP)

A config-driven PDF forms data extractor with a Streamlit UI. Upload one or more PDFs, extract configured key:value fields, fall back to OCR for scanned PDFs, visualize results with confidence and logs, and persist to SQLite via SQLAlchemy.

## Problem Statement

Create a config-driven PDF forms data extractor with a Streamlit UI that:
- Uploads one or more PDFs
- Extracts configured key:value fields (e.g., `customer_name`, `branch_name`, `claim_type`)
- Uses text extraction first; falls back to OCR for scanned PDFs
- Shows results in the UI with confidence scores and basic logs
- Persists results to SQLite via SQLAlchemy


## Architecture Overview

```
[Streamlit UI]
   |-- upload PDFs, choose config, toggle OCR
   v
[PDF Reader]
   |-- pdfplumber text per page
   |-- text density heuristic
   |-- optional OCR via pdf2image + pytesseract
   v
[Extractors Pipeline]
   |-- regex (named group (?P<val>...))
   |-- keyword_window (window around keywords)
   |-- table_lookup (basic table parsing)
   v
[Persistence]
   |-- SQLAlchemy models (SQLite)
   |-- documents, extractions, configs
   v
[Exports]
   |-- JSON / CSV / Enriched JSON
```

## Repo Layout

```
axa-pdf-extractor/
  app/
    main_streamlit.py
    api.py
    extractors/
      __init__.py
      base.py
      regex_extractor.py
      keyword_window.py
      table_extractor.py
      ocr.py
    io/
      pdf_reader.py
      storage.py
      cache.py
      disk_cache.py
    models/
      db.py
      schemas.py
    config/
      default_fields.yaml
    utils.py
  tests/
    conftest.py
    data/
      (generated at test-time)
    test_extractors.py
    test_pdf_reader.py
    test_end_to_end.py
  docs/ARCHITECTURE.md
  .github/workflows/ci.yml
  .env.example
  requirements.txt
  Dockerfile
  README.md
  LICENSE
```

## Setup

Prerequisites:
- Python 3.10+
- Tesseract OCR installed (`tesseract` in PATH)
- Poppler installed for `pdf2image` (`pdftoppm` in PATH)

On macOS (Homebrew):
- `brew install tesseract`
- `brew install poppler`

### Create venv and install

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Run the Streamlit app

```
streamlit run app/main_streamlit.py
```

The UI lets you upload PDFs, select/configure fields, toggle OCR fallback, view per-page raw text, see extraction confidence and logs, and save to the database. You can download results as JSON/CSV/Enriched JSON.

### Run the FastAPI backend (optional)

```
uvicorn app.api:app --reload
```

Endpoints:
- `POST /extract/enriched` (multipart file) → runs extraction, persists, returns Enriched JSON
- `GET  /exports/enriched/{document_id}` → returns Enriched JSON for a saved run

Example:
```
curl -F "file=@tests/sample.pdf" http://127.0.0.1:8000/extract/enriched
```

### Running tests

```
pytest -q
```

### Docker

```
docker build -t axa-pdf-extractor .
docker run -p 8501:8501 axa-pdf-extractor
```

Note: The container includes Python dependencies but not system packages. For OCR, ensure Tesseract and Poppler are available in the container or mount them accordingly.

## Config

Fields are configured in `app/config/default_fields.yaml`. Each field can define multiple strategies (in order):
- `regex`: uses a named group `(?P<val>...)` to capture the value
- `keyword_window`: finds keywords and returns text around them (window in chars)
- `table_lookup` (optional): searches table-like structures

## Confidence Scoring

- Regex from text: 0.90, OCR: 0.85
- Keyword window from text: 0.70, OCR: 0.65
- Table lookup: 0.80

Highest-confidence result per field wins if multiple strategies/pages return values.

## Caching & Performance

- In-memory cache for page images
- Disk cache for page text/OCR at `data/cache/<sha256>/<mode>/<page>.txt`
- Parallel per-page processing (ThreadPoolExecutor) to speed up OCR-heavy documents

## Validation & Security

- File size limit (`MAX_UPLOAD_MB`, default 25MB) and MIME check (PDF) enforced in both UI and API
- Local SQLite DB is ignored by Git; avoid pushing PII
- Optionally mask values in logs/exports for sensitive deployments

## Logging & Correlation IDs

- A short correlation id is generated per upload (`app/utils.py`) and logged during processing to tie events together across modules.
- Streamlit UI shows issues in-session; server logs contain structured context.

## Persistence & Migrations

- SQLite via SQLAlchemy models
- Versioned schema upgrades are applied at startup using a simple `meta` table with `schema_version`

## CI & Code Quality

- GitHub Actions workflow runs on push/PR:
  - Lint (ruff)
  - Type-check (mypy)
  - Tests (pytest)

## Configuration (.env)

See `.env.example` for all variables:
- `DATABASE_URL` – SQLite path (default `sqlite:///./data/app.db`)
- `OCRTESSERACT_LANG` – OCR language (default `eng`)
- `OCR_TEXT_DENSITY_THRESHOLD` – OCR trigger threshold (default `0.0005`)
- `AXA_CACHE_DIR` – disk cache root (default `data/cache`)
- `MAX_UPLOAD_MB` – max upload size in MB (default `25`)
- `LOG_LEVEL` – logging level (default `INFO`)

## Scalability & Next Steps

- Add caching layer for page text and OCR results (done: disk cache)
- Batch processing queue (Celery/RQ) and async workers
- Pluggable extractors and ML-based extractors
- FastAPI backend to serve extraction API (done) + richer validation rules
- Structured logs shipped to APM; configurable PII retention

## Security Notes

- No PII stored beyond local SQLite database unless configured
- Do not upload PDFs to third-party services
- Limit access to the DB file and logs

## Highlights (best-effort)

- The app computes word bounding boxes via pdfplumber and draws highlight rectangles over page images for matched spans (primarily for regex results). Open the “Highlights” expander after running an extraction.

## Evaluation (precision/recall)

- Add a small ground truth file mapping PDFs to expected fields, e.g.:
```
{
  "sample_text.pdf": {"customer_name": "Jane Doe", "branch_name": "Warsaw Central", "claim_type": "Accident"}
}
```
- Run the CLI:
```
python -m app.eval_cli --pdf-dir tests/data --ground-truth tests/ground_truth.json
```
- Output includes per-field TP/FP/FN and P/R/F1, plus overall metrics.
