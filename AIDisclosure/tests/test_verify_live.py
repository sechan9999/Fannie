"""Quote verification on disclosure text that is not in the synthetic 'Field: value' form."""
import json
from datetime import date

from aidr.checks import (FIELDS, evaluate_system, load_criteria, locate_in_system, system_bounds,
                         verify_fields)

BLOCK = """## System 1: Income reader
- **Vendor:** Third-party (Acme AI)
Model Type -  Generative  (LLM)
purpose: Reads paystubs and
   W-2 forms for underwriters
Credit Decision Impact: Indirect; underwriter decides
Validation: Accuracy test on 1,000 files, completed 2026-09-30"""


def _reply(**fields):
    return "```json\n" + json.dumps({f: {"value": v, "quote": q} for f, (v, q) in fields.items()}) + "\n```"


def test_spacing_case_markdown_and_multiline_entries_confirm():
    out = _reply(**{
        "Vendor": ("Third-party (Acme AI)", "**Vendor:** Third-party (Acme AI)"),
        "Model Type": ("Generative (LLM)", "Model Type - Generative (LLM)"),
        "Purpose": ("Reads paystubs and W-2 forms for underwriters", "purpose: Reads paystubs and"),
        "Credit Decision Impact": ("Indirect; underwriter decides", "Credit Decision Impact:  Indirect;  underwriter decides"),
        "Validation": ("Accuracy test on 1,000 files, completed 2026-09-30",
                       "Validation: Accuracy test on 1,000 files, completed 2026-09-30"),
    })
    res = verify_fields(BLOCK, out)
    for f in ("Vendor", "Model Type", "Purpose", "Credit Decision Impact", "Validation"):
        assert res[f]["status"] == "CONFIRMED", (f, res[f])
        assert res[f]["quote"] in BLOCK            # stored quote is the disclosure's own text
    assert res["Human Oversight"]["status"] == "ABSENT"


def test_smoothed_value_and_wrong_line_stay_unsupported():
    out = _reply(**{
        "Validation": ("Independent validation completed 2026-11-01",
                       "Validation: Accuracy test on 1,000 files, completed 2026-09-30"),
        "Vendor": ("Generative (LLM)", "Model Type - Generative (LLM)"),
    })
    res = verify_fields(BLOCK, out)
    assert res["Validation"]["status"] == "UNSUPPORTED" and "differs" in res["Validation"]["note"]
    assert res["Vendor"]["status"] == "UNSUPPORTED" and "not the Vendor entry" in res["Vendor"]["note"]


def test_vague_language_in_any_ai01_field_routes_to_review():
    fields = {f: {"value": None, "quote": None, "status": "ABSENT", "note": ""} for f in FIELDS}
    for f, v in {"Vendor": "In-house", "Model Type": "Machine learning", "Credit Decision Impact": "None",
                 "Purpose": "Assists staff where appropriate"}.items():
        fields[f] = {"value": v, "quote": f"{f}: {v}", "status": "CONFIRMED", "note": ""}
    ai01 = next(x for x in evaluate_system("LND01", 1, "S", fields, date(2026, 11, 1), load_criteria())
                if x["check"] == "AI-01")
    assert ai01["status"] == "REVIEW" and "Purpose" in ai01["reason"]


def test_highlight_stays_inside_the_cited_system():
    doc = ("Submitted: 2026-11-01\n## System 1: A\nVendor: In-house\n\n"
           "## System 2: B\nVendor: Third-party (Acme AI)\nHuman Oversight: None")
    b = system_bounds(doc)
    assert locate_in_system(doc, "Vendor: In-house", b[1]) is not None
    assert locate_in_system(doc, "Vendor: Third-party (Acme AI)", b[1]) is None   # lives in system 2
    s, e = locate_in_system(doc, "Vendor: Third-party (Acme AI)", b[2])
    assert doc[s:e] == "Vendor: Third-party (Acme AI)"
