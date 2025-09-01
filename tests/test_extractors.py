from app.extractors.regex_extractor import RegexExtractor
from app.extractors.keyword_window import KeywordWindowExtractor


def test_regex_extractor_basic():
    text = "Customer Name: Jane Doe\nOther: X"
    cfg = {"pattern": r"Customer Name\s*[:\-]\s*(?P<val>[A-Za-z ,.'-]+)", "ignore_case": True}
    ex = RegexExtractor()
    res = ex.extract(field_name="customer_name", field_cfg=cfg, page_text=text)
    assert res is not None
    assert res.field == "customer_name"
    assert res.value == "Jane Doe"
    assert 0.8 < res.confidence <= 0.95


def test_keyword_window_extractor():
    text = "foo bar\nClaim Type: Accident and more text"
    cfg = {"keywords": ["claim type"], "window": 30}
    ex = KeywordWindowExtractor()
    res = ex.extract(field_name="claim_type", field_cfg=cfg, page_text=text)
    assert res is not None
    assert res.field == "claim_type"
    assert "Claim Type: Accident" in res.value
    assert 0.6 < res.confidence <= 0.75

