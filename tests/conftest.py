import io
import os
from pathlib import Path
from typing import Iterator

import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


@pytest.fixture(scope="session")
def tests_dir() -> Path:
    return Path(__file__).parent


def _make_pdf(path: Path, lines: list[str]) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 72
    for line in lines:
        c.drawString(72, y, line)
        y -= 18
    c.showPage()
    c.save()


@pytest.fixture(scope="session")
def sample_text_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    p = tmp_path_factory.mktemp("data") / "sample_text.pdf"
    lines = [
        "Customer Name: Jane Doe",
        "Branch Name: Warsaw Central",
        "Claim Type: Accident",
    ]
    _make_pdf(p, lines)
    return p


@pytest.fixture(scope="session")
def sample_scanned_like_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    # This will still be text-based, but tests can mock OCR path to simulate scanned PDFs
    p = tmp_path_factory.mktemp("data") / "sample_scanned.pdf"
    lines = [
        "Customer Name: John Smith",
        "Branch Name: Paris Nord",
        "Claim Type: Theft",
    ]
    _make_pdf(p, lines)
    return p

