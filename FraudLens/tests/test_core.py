import json

import pytest

from fraudlens.cli import build
from fraudlens.detect import build_cases
from fraudlens.evaluate import case_truth, score_decisions
from fraudlens.extract import SimulatedLLMExtractor, extract_all, extract_loan, verify
from fraudlens.models import CONFIRMED, ESTIMATED, UNSUPPORTED
from fraudlens.synth import generate


@pytest.fixture(scope="module")
def portfolio():
    loans = generate(seed=3, n_background=400)
    extract_all(loans, seed=5)
    return loans


def clean(loan):
    extract_loan(loan, SimulatedLLMExtractor(scan_drop=0, scan_misread=0, digital_err=0))
    return loan


def test_clean_extraction_is_fully_confirmed():
    loan = clean(generate(seed=1, n_background=5)[0])
    assert all(f.status == CONFIRMED for f in loan.facts.values())
    base = loan.facts["base_pay"]
    page = next(p for p in loan.pages if p.doc_id == base.source["doc_id"])
    assert page.text[base.source["start"]:base.source["end"]] == base.source["quote"]


def test_verifier_separates_estimated_from_unsupported():
    loan = generate(seed=1, n_background=5)[0]
    pages = {p.doc_id: p for p in loan.pages}
    stub = next(p for p in loan.pages if p.doc_type == "paystub")
    prop = SimulatedLLMExtractor(scan_drop=0, scan_misread=0, digital_err=0).propose("base_pay", stub)
    assert verify("base_pay", prop, pages)[0] == CONFIRMED
    assert verify("base_pay", {**prop, "quote": None}, pages)[0] == ESTIMATED
    status, note = verify("base_pay", {**prop, "value": prop["value"] + 100}, pages)
    assert status == UNSUPPORTED and "source says" in note
    ytd_line = [l for l in stub.text.splitlines() if l.startswith("YTD Gross")][0]
    start = stub.text.index(ytd_line)
    wrong_label = {**prop, "start": start, "end": start + len(ytd_line), "quote": ytd_line}
    assert verify("base_pay", wrong_label, pages) == (UNSUPPORTED, "cited line lacks this field's label")


def test_every_ring_is_cross_lender(portfolio):
    rings = {}
    for l in portfolio:
        if l.truth_ring:
            rings.setdefault(l.truth_ring, set()).add(l.lender)
    assert len(rings) == 13 and all(len(v) >= 2 for v in rings.values())


def test_top_cases_are_mostly_fraud_and_only_visible_cross_lender(portfolio):
    cases = build_cases(portfolio)
    truth = case_truth(cases, portfolio)
    top = cases[:8]
    fraud = [c for c in top if truth[c.case_id]["is_fraud"]]
    assert len(fraud) >= 6
    # a large appraisal ring can put 3+ loans at one lender, so not every ring is hidden locally
    assert sum(c.cross_lender_only for c in fraud) >= len(fraud) - 1


def test_single_lender_view_misses_fake_employer_ring(portfolio):
    from fraudlens.detect import shared_employer
    ring = [l for l in portfolio if l.truth_type == "fake_employer"]
    assert shared_employer(ring)
    for lender in {l.lender for l in ring}:
        assert not shared_employer([l for l in portfolio if l.lender == lender])


def test_unsupported_fact_is_not_used_for_detection():
    loan = clean(generate(seed=1, n_background=5)[0])
    f = loan.facts["employer_phone"]
    f.status = UNSUPPORTED
    assert loan.v("employer_phone") is None
    f.status = ESTIMATED
    assert loan.v("employer_phone") == f.value


def test_score_decisions():
    truth = {"C1": {"is_fraud": True}, "C2": {"is_fraud": False}, "C3": {"is_fraud": True}}
    r = score_decisions({"C1": {"decision": "fraud"}, "C2": {"decision": "not_fraud"},
                         "C3": {"decision": "need_info"}}, truth)
    assert r["confirmed_fraud"] == 1 and r["false_positive_rate"] == 0.5 and r["agreement_with_synthetic_truth"] == 1.0


def test_app_build_hides_truth(tmp_path):
    build(tmp_path, seed=3, n_background=300)
    html = (tmp_path / "app.html").read_text(encoding="utf-8")
    assert "__DATA__" not in html and "truth_ring" not in html and "is_fraud" not in html
    data = json.loads((tmp_path / "cases.json").read_text(encoding="utf-8"))
    assert data["cases"] and all(c["evidence"] for c in data["cases"])


def test_review_threshold_splits_queue(portfolio, tmp_path):
    from fraudlens.evaluate import queue_metrics
    cases = build_cases(portfolio)
    truth = case_truth(cases, portfolio)
    q = queue_metrics(cases, truth, portfolio, 4.0)
    assert q["review_cases"] + q["monitor_cases"] == len(cases) and q["monitor_cases"] > 0
    overall = sum(t["is_fraud"] for t in truth.values()) / len(truth)
    assert q["review_precision"] > overall
    assert queue_metrics(cases, truth, portfolio, 0.0)["monitor_cases"] == 0

    build(tmp_path, seed=3, n_background=300, review_threshold=4.0)
    data = json.loads((tmp_path / "cases.json").read_text(encoding="utf-8"))
    assert data["review_threshold"] == 4.0
    assert all((c["queue"] == "review") == (c["score"] >= 4.0) for c in data["cases"])
