import io
import json

import yaml

from app.extractors import run_strategies
from app.io.pdf_reader import read_pdf_with_ocr_fallback


def test_end_to_end_text_pdf(sample_text_pdf):
    # Load default config
    import os

    cfg_path = os.path.join(os.path.dirname(__file__), "..", "app", "config", "default_fields.yaml")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    pages = read_pdf_with_ocr_fallback(str(sample_text_pdf), enable_ocr=False)

    found = {}
    for p in pages:
        for field_name, field_cfg in cfg.items():
            res = run_strategies(field_name, field_cfg.get("strategies", []), p.text, p.image, p.tables, is_ocr=False)
            if res:
                found[field_name] = res.value

    assert found["customer_name"].lower().startswith("jane")
    assert "warsaw" in found["branch_name"].lower()
    assert "accident" in found["claim_type"].lower()

