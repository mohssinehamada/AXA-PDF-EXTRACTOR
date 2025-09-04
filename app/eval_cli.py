from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Tuple

from app.io.pdf_reader import read_pdf_with_ocr_fallback
from app.extractors import run_strategies
from app.main_streamlit import load_default_config


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 0.0

    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 0.0

    def f1(self) -> float:
        p, r = self.precision(), self.recall()
        return 2 * p * r / (p + r) if (p + r) else 0.0


def normalize(name: str, value: str) -> str:
    v = (value or "").strip()
    if name in {"customer_name", "branch_name"}:
        return v.title()
    if name == "claim_type":
        return v.upper()
    return v


def evaluate(pdf_dir: str, ground_truth_path: str) -> Tuple[Dict[str, Counts], Counts]:
    with open(ground_truth_path, "r", encoding="utf-8") as f:
        gt = json.load(f)
    config = load_default_config()

    per_field: Dict[str, Counts] = defaultdict(Counts)
    overall = Counts()

    for fname, fields in gt.items():
        pdf_path = os.path.join(pdf_dir, fname)
        if not os.path.exists(pdf_path):
            continue
        pages = read_pdf_with_ocr_fallback(pdf_path, enable_ocr=True)
        preds: Dict[str, str] = {}
        for p in pages:
            for field_name, field_cfg in config.items():
                res = run_strategies(field_name, field_cfg.get("strategies", []), p.text, p.image, p.tables, is_ocr=p.used_ocr)
                if res and (field_name not in preds or res.confidence > 0.0):
                    preds[field_name] = normalize(field_name, res.value)

        for field_name, expected in fields.items():
            expected_n = normalize(field_name, expected)
            pred = preds.get(field_name)
            c = per_field[field_name]
            if pred == expected_n:
                c.tp += 1
                overall.tp += 1
            else:
                if pred is None:
                    c.fn += 1
                    overall.fn += 1
                else:
                    c.fp += 1
                    overall.fp += 1

    return per_field, overall


def main():
    ap = argparse.ArgumentParser(description="Evaluate extraction quality against ground truth")
    ap.add_argument("--pdf-dir", required=True, help="Directory containing test PDFs")
    ap.add_argument("--ground-truth", required=True, help="Path to ground_truth.json")
    args = ap.parse_args()

    per_field, overall = evaluate(args.pdf_dir, args.ground_truth)
    print("Field, TP, FP, FN, P, R, F1")
    for f, c in per_field.items():
        print(f"{f}, {c.tp}, {c.fp}, {c.fn}, {c.precision():.2f}, {c.recall():.2f}, {c.f1():.2f}")
    print("OVERALL, {tp}, {fp}, {fn}, {p:.2f}, {r:.2f}, {f1:.2f}".format(tp=overall.tp, fp=overall.fp, fn=overall.fn, p=overall.precision(), r=overall.recall(), f1=overall.f1()))


if __name__ == "__main__":
    main()
