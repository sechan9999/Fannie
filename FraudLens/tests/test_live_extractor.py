import json

from fraudlens.extract import PATTERNS, LiveLLMExtractor, SimulatedLLMExtractor, extract_loan
from fraudlens.models import CONFIRMED, ESTIMATED, UNSUPPORTED
from fraudlens.synth import generate


def _fake(loan, override=None, fence=True):
    """Fake model: for each page, answers every field it is asked for with the true value and line."""
    ref = SimulatedLLMExtractor(seed=0, scan_drop=0, scan_misread=0, digital_err=0)

    def complete(prompt):
        doc_id = prompt.split("[doc_id=")[1].split("]")[0]
        page = next(p for l in [loan] for p in l.pages if p.doc_id == doc_id)
        out = {}
        for name, (doc_type, _) in PATTERNS.items():
            if doc_type == page.doc_type:
                prop = ref.propose(name, page)
                out[name] = {"value": prop["value"], "quote": prop["quote"]}
        out.update(override or {})
        body = json.dumps(out)
        return "```json\n" + body + "\n```" if fence else body
    return complete


def test_one_call_per_page_and_all_confirmed():
    loan = generate(7, 50)[0]
    ex = LiveLLMExtractor(_fake(loan))
    extract_loan(loan, ex)
    assert ex.calls == len(loan.pages) == 3
    assert all(f.status == CONFIRMED for f in loan.facts.values()), {n: f.note for n, f in loan.facts.items()}


def test_paraphrase_misread_and_bad_reply():
    loan = generate(7, 50)[0]
    stub = next(p for p in loan.pages if p.doc_type == "paystub")
    base = SimulatedLLMExtractor(seed=0, scan_drop=0, scan_misread=0, digital_err=0).propose("base_pay", stub)
    bad = {"employer": {"value": "Acme", "quote": "works at Acme"},                  # quote not on page
           "base_pay": {"value": base["value"] + 100, "quote": base["quote"]}}       # value differs from line
    extract_loan(loan, LiveLLMExtractor(_fake(loan, bad)))
    assert loan.facts["employer"].status == ESTIMATED
    assert loan.facts["base_pay"].status == UNSUPPORTED
    loan2 = generate(7, 50)[1]
    extract_loan(loan2, LiveLLMExtractor(lambda p: "I can't read this document."))
    assert all(f.status == UNSUPPORTED for n, f in loan2.facts.items() if n in PATTERNS)
