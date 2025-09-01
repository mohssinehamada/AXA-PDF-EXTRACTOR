from unittest import mock

from app.io.pdf_reader import read_pdf_with_ocr_fallback


def test_pdf_reader_text_only(sample_text_pdf):
    pages = read_pdf_with_ocr_fallback(str(sample_text_pdf), enable_ocr=False)
    assert len(pages) >= 1
    assert any("Customer Name" in p.text for p in pages)
    assert all(not p.used_ocr for p in pages)


def test_pdf_reader_with_ocr_mock(sample_scanned_like_pdf):
    # Force OCR path by setting density threshold high and mocking OCR output
    with mock.patch("app.extractors.ocr.page_to_image") as m_img, mock.patch(
        "app.extractors.ocr.ocr_image_to_text", return_value="Customer Name: OCR Jane"
    ):
        m_img.return_value = object()  # non-None sentinel
        pages = read_pdf_with_ocr_fallback(str(sample_scanned_like_pdf), enable_ocr=True, density_threshold=999999)
    assert len(pages) >= 1
    assert any("OCR Jane" in p.text for p in pages)
    assert any(p.used_ocr for p in pages)

