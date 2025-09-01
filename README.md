# AXA PDF Forms Data Extractor (MVP)

A config-driven PDF forms data extractor with a Streamlit UI. Upload one or more PDFs, extract configured key:value fields, fall back to OCR for scanned PDFs, visualize results with confidence and logs, and persist to SQLite via SQLAlchemy.

## Problem Statement

Create a config-driven PDF forms data extractor with a Streamlit UI that:
- Uploads one or more PDFs
- Extracts configured key:value fields (e.g., `customer_name`, `branch_name`, `claim_type`)
- Uses text extraction first; falls back to OCR for scanned PDFs
- Shows results in the UI with confidence scores and basic logs
- Persists results to SQLite via SQLAlchemy
- Includes tests (pytest), clear README, and a Dockerfile
- Is easy to extend and discuss in an interview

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
   |-- JSON / CSV
```

## Repo Layout

```
axa-pdf-extractor/
  app/
    main_streamlit.py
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
    models/
      db.py
      schemas.py
    config/
      default_fields.yaml
  tests/
    conftest.py
    data/
      (generated at test-time)
    test_extractors.py
    test_pdf_reader.py
    test_end_to_end.py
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

### Run the app

```
streamlit run app/main_streamlit.py
```

The UI lets you upload PDFs, select/configure fields, toggle OCR fallback, view per-page raw text, see extraction confidence and logs, and save to the database. You can download results as JSON/CSV.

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

## Scalability & Next Steps

- Add caching layer for page text and OCR results (filesystem or Redis)
- Batch processing queue (Celery/RQ) and async workers
- Pluggable extractors and ML-based extractors
- FastAPI backend to serve extraction API; Streamlit as client
- Structured logs shipped to APM; configurable PII retention

## Security Notes

- No PII stored beyond local SQLite database unless configured
- Do not upload PDFs to third-party services
- Limit access to the DB file and logs
