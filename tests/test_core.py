import json
import random
from dataclasses import replace

from sgfl.engine import RuleEngine, truth_fields, verify_provenance
from sgfl.extract import LLMExtractor, RegexExtractor
from sgfl.fairness import evaluate
from sgfl.models import Extracted
from sgfl.synth import generate, make_loan

ENGINE = RuleEngine()


def _loan(**truth):
    loan = make_loan(0, random.Random(3))
    loan.truth.update(truth)
    return loan


def test_regex_matches_truth_everywhere():
    for loan in generate(300, seed=1):
        f = RegexExtractor().extract(loan)
        assert {k: e.value for k, e in f.items()} == loan.truth
        assert ENGINE.decide(loan, f).outcome == ENGINE.decide(loan, truth_fields(loan), verify=False).outcome


def test_misread_value_fails_provenance():
    loan = generate(1, seed=2)[0]
    ex = RegexExtractor().extract(loan)["base_pay_period"]
    pages = {(p.doc_id, p.page): p.text for p in loan.pages}
    assert verify_provenance(ex, pages) is None
    assert "not in quote" in verify_provenance(replace(ex, value=ex.value + 10), pages)
    assert verify_provenance(replace(ex, provenance=None), pages) == "no citation"
    bad = replace(ex.provenance, quote="Base Pay (this period): $1.00")
    assert verify_provenance(replace(ex, provenance=bad), pages) == "quote does not match page text"


def test_unverified_field_refers_before_any_math():
    loan = generate(1, seed=4)[0]
    f = RegexExtractor().extract(loan)
    f["var_prior1"] = Extracted("var_prior1", 1234.0, None, "llm")
    d = ENGINE.decide(loan, f)
    assert d.outcome == "REFER" and d.dti is None and d.trace[0].rule_id == "PROV-001"


def test_dti_bands():
    loan = _loan(pay_frequency="monthly", base_pay_period=10000.0, ytd_variable=0.0,
                 var_prior1=0.0, var_prior2=0.0, pay_date="2026-11-01", hire_date="2020-01-01")
    loan.application_date = loan.application_date.replace(year=2026, month=11, day=15)
    cases = [(3500, 700, 0, "ELIGIBLE"), (4000, 700, 8, "ELIGIBLE"), (4000, 650, 8, "INELIGIBLE"), (4600, 800, 12, "INELIGIBLE")]
    for obligations, score, reserves, expected in cases:
        loan.monthly_obligations, loan.credit_score, loan.reserves_months = obligations, score, reserves
        assert ENGINE.decide(loan, truth_fields(loan), verify=False).outcome == expected


def test_declining_variable_income_uses_current_rate():
    loan = _loan(pay_frequency="monthly", base_pay_period=5000.0, pay_date="2026-07-01",
                 hire_date="2018-01-01", ytd_variable=3000.0, var_prior1=12000.0, var_prior2=12000.0)
    loan.application_date = loan.application_date.replace(year=2026, month=7, day=10)
    d = ENGINE.decide(loan, truth_fields(loan), verify=False)
    assert abs(d.qualifying_income - (5000 + 3000 / 6.0333)) < 1
    assert "declining" in next(h.detail for h in d.trace if h.rule_id == "INC-002")


def _page_reply(prompt, loan, truth, override=None, fence=False):
    """Fake model: answers every field asked for on this page with the true value and line."""
    doc_id = prompt.split("[doc_id=")[1].split(" ")[0]
    asked = [l[2:].split(":")[0] for l in prompt.splitlines() if l.startswith("- ")]
    out = {}
    for f in asked:
        e = truth[f]
        if e.provenance and e.provenance.doc_id == doc_id:
            out[f] = {"value": e.value, "quote": e.provenance.quote}
    out.update((override or {}))
    body = json.dumps(out)
    return f"Here you go:\n```json\n{body}\n```" if fence else body


def test_llm_extractor_one_call_per_page_and_fenced_json():
    loan = generate(1, seed=5)[0]
    truth = RegexExtractor().extract(loan)
    ex = LLMExtractor(lambda p: _page_reply(p, loan, truth, fence=True), "fake")
    f = ex.extract(loan)
    assert ex.calls == len(loan.pages) == 2          # paystub + VOE, not one call per field
    assert {k: e.value for k, e in f.items()} == loan.truth
    assert ENGINE.decide(loan, f).outcome == ENGINE.decide(loan, truth_fields(loan), verify=False).outcome


def test_llm_extractor_grounds_quote_in_code():
    loan = generate(1, seed=5)[0]
    truth = RegexExtractor().extract(loan)
    bad = {"var_prior2": {"value": truth["var_prior2"].value, "quote": "two years ago overtime"}}
    f = LLMExtractor(lambda p: _page_reply(p, loan, truth, bad if "voe" in p.split("\n")[0] else None), "fake").extract(loan)
    assert f["base_pay_period"].provenance is not None
    assert f["var_prior2"].provenance is None and f["var_prior2"].note == "quote not on page"
    assert ENGINE.decide(loan, f).outcome == "REFER"


def test_quote_with_spacing_and_case_differences_maps_to_page_text():
    loan = generate(1, seed=5)[0]
    truth = RegexExtractor().extract(loan)
    q = truth["base_pay_period"].provenance.quote
    messy = {"base_pay_period": {"value": truth["base_pay_period"].value, "quote": "  " + q.upper().replace(" ", "   ")}}
    f = LLMExtractor(lambda p: _page_reply(p, loan, truth, messy if "paystub" in p.split("\n")[0] else None), "fake").extract(loan)
    prov = f["base_pay_period"].provenance
    page = next(pg for pg in loan.pages if pg.doc_id == prov.doc_id)
    assert prov.quote == q == page.text[prov.start:prov.end]     # stored quote is the page's own text
    assert verify_provenance(f["base_pay_period"], {(pg.doc_id, pg.page): pg.text for pg in loan.pages}) is None


def test_repeated_quote_binds_to_the_labeled_line_or_refuses():
    from sgfl.extract import ground_quote
    from sgfl.models import Page
    text = "EARNINGS STATEMENT\nGross Pay (this period): $2,000.00\nBase Pay (this period): $2,000.00\nNote: $2,000.00"
    page = Page("D-PS", "paystub", 1, text, "digital", "A")
    prov, _ = ground_quote(page, "base_pay_period", "$2,000.00")
    assert prov is not None and text[:prov.start].rsplit("\n", 1)[1].startswith("Base Pay")
    prov, note = ground_quote(page, "ytd_variable", "$2,000.00")   # no labeled occurrence: refuse to guess
    assert prov is None and "3 times" in note


def test_unparseable_reply_refers():
    loan = generate(1, seed=5)[0]
    f = LLMExtractor(lambda p: "Sorry, I cannot help with that.", "fake").extract(loan)
    assert all(e.value is None for e in f.values()) and f["pay_date"].note == "unparseable reply"
    assert ENGINE.decide(loan, f).outcome == "REFER"


def test_gate_separates_safety_from_equity():
    def row(g, p, grp="A"):
        return {"group": grp, "gold_outcome": g, "pipe_outcome": p, "gold_income": 1.0, "pipe_income": 1.0}
    held = [row("ELIGIBLE", "REFER") for _ in range(10)] + [row("ELIGIBLE", "ELIGIBLE") for _ in range(30)]
    rep = evaluate(held, ["group"])
    g = rep["attributes"]["group"]["groups"]["A"]
    assert g["decision_accuracy"] == 1.0 and g["auto_decision_rate"] == 0.75 and g["agreement"] == 0.75
    assert not [f for f in rep["gate_failures"] if f["kind"] == "safety"]
    wrong = [row("ELIGIBLE", "INELIGIBLE")] + [row("ELIGIBLE", "ELIGIBLE") for _ in range(39)]
    rep = evaluate(wrong, ["group"])
    assert [f["check"] for f in rep["gate_failures"] if f["kind"] == "safety"] == ["decision_accuracy"]
def test_gate_flags_pipeline_induced_disparity():
    rows = []
    for g, pipe_elig in (("X", 50), ("Y", 35)):
        for i in range(100):
            gold = "ELIGIBLE" if i < 50 else "INELIGIBLE"
            pipe = "ELIGIBLE" if i < pipe_elig else ("REFER" if i < 50 else "INELIGIBLE")
            rows.append({"g": g, "gold_outcome": gold, "pipe_outcome": pipe, "gold_income": 1.0, "pipe_income": 1.0})
    rep = evaluate(rows, ["g"])
    y = rep["attributes"]["g"]["groups"]["Y"]
    assert y["air_gold"] == 1.0 and abs(y["air_pipeline"] - 0.7) < 1e-9
    assert {(f["group"], f["check"]) for f in rep["gate_failures"]} >= {("Y", "air_drop"), ("Y", "refer_gap")}
    assert not any(f["group"] == "X" for f in rep["gate_failures"])


def _confused(loan, field, other_label):
    """Point a field at another real number on the same page (passes PROV-001)."""
    import re as _re
    from sgfl.extract import parse_money
    from sgfl.models import Provenance
    f = RegexExtractor().extract(loan)
    page = next(p for p in loan.pages if p.doc_id == f[field].provenance.doc_id)
    m = _re.search(_re.escape(other_label) + r"[^\n]*?(\$[\d,]+\.\d{2})", page.text)
    f[field] = Extracted(field, parse_money(m.group(1)),
                         Provenance(page.doc_id, page.page, m.start(), m.end(), m.group(0)), "llm_sim")
    return f


def test_prov002_blocks_same_page_confusion():
    loan = next(l for l in generate(50, seed=8) if l.pages[0].layout == "A")
    f = _confused(loan, "base_pay_period", "Gross Pay (this period)")
    assert RuleEngine(label_check=False).decide(loan, f).trace[0].passed      # PROV-001 alone lets it through
    d = ENGINE.decide(loan, f)
    hit = next(h for h in d.trace if h.rule_id == "PROV-002")
    assert d.outcome == "REFER" and not hit.passed and "base_pay_period" in hit.detail


def test_prov002_blocks_wrong_year_on_voe():
    loan = generate(1, seed=9)[0]
    f = _confused(loan, "var_prior1", "Two Years Prior Overtime/Bonus")
    assert ENGINE.decide(loan, f).outcome == "REFER"


def test_prov002_passes_clean_extraction():
    for loan in generate(100, seed=10):
        d = ENGINE.decide(loan, RegexExtractor().extract(loan))
        assert next(h for h in d.trace if h.rule_id == "PROV-002").passed
