"""Deterministic rule engine. The LLM proposes values; only this module decides eligibility."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Optional

from .extract import PATTERNS, parse_money
from .models import (NUMERIC_FIELDS, REQUIRED_FIELDS, Decision, Extracted, LoanFile,
                     Provenance, RuleHit, ytd_months)

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "rules" / "income_dti_rules.json"
NUM_RE = re.compile(r"\$?[\d,]+(?:\.\d+)?")


def load_rules(path: Path = DEFAULT_RULES) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))["rules"]


def verify_provenance(ex: Extracted, pages: dict[tuple[str, int], str]) -> Optional[str]:
    """Return None if the value is grounded, else the reason it is not."""
    if ex.value is None:
        return "missing value"
    p: Optional[Provenance] = ex.provenance
    if p is None:
        return "no citation"
    text = pages.get((p.doc_id, p.page))
    if text is None:
        return "cited page does not exist"
    if text[p.start:p.end] != p.quote:
        return "quote does not match page text"
    if ex.name in NUMERIC_FIELDS:
        nums = [float(n.replace("$", "").replace(",", "")) for n in NUM_RE.findall(p.quote)]
        if not any(abs(n - float(ex.value)) < 0.005 for n in nums):
            return f"value {ex.value} not in quote"
    elif str(ex.value) not in p.quote:
        return f"value {ex.value!r} not in quote"
    return None


def verify_label(ex: Extracted, doc_types: dict[tuple[str, int], str]) -> Optional[str]:
    """PROV-002: the quote must be this field's labeled line, not another number on the page."""
    p = ex.provenance
    cited_type = doc_types.get((p.doc_id, p.page))
    for doc_type, pat in PATTERNS[ex.name]:
        if doc_type != cited_type:
            continue
        m = re.search(pat, p.quote)
        if m:
            raw = m.group(1)
            same = (abs(parse_money(raw) - float(ex.value)) < 0.005 if ex.name in NUMERIC_FIELDS
                    else raw == str(ex.value))
            return None if same else f"labeled value {raw} != {ex.value}"
    expected = {d for d, _ in PATTERNS[ex.name]}
    if cited_type not in expected:
        return f"cited {cited_type} page, expected {'/'.join(sorted(expected))}"
    return f"quote lacks {ex.name} label: {p.quote.strip()[:40]!r}"


class RuleEngine:
    def __init__(self, rules: Optional[dict] = None, label_check: bool = True):
        self.r = rules or load_rules()
        self.label_check = label_check

    def _hit(self, rid: str, ok: bool, detail: str) -> RuleHit:
        return RuleHit(rid, ok, detail, self.r[rid]["citation"])

    def decide(self, loan: LoanFile, fields: dict[str, Extracted], verify: bool = True) -> Decision:
        trace: list[RuleHit] = []
        refer = False

        # PROV-001: grounding gate before any arithmetic
        if verify:
            pages = {(pg.doc_id, pg.page): pg.text for pg in loan.pages}
            bad = {f: verify_provenance(fields[f], pages) for f in REQUIRED_FIELDS}
            bad = {f: why for f, why in bad.items() if why}
            trace.append(self._hit("PROV-001", not bad, "; ".join(f"{f}: {w}" for f, w in bad.items()) or "all grounded"))
            if bad:
                return Decision(loan.loan_id, "REFER", None, None, trace)
            if self.label_check:
                types = {(pg.doc_id, pg.page): pg.doc_type for pg in loan.pages}
                bad = {f: verify_label(fields[f], types) for f in REQUIRED_FIELDS}
                bad = {f: why for f, why in bad.items() if why}
                trace.append(self._hit("PROV-002", not bad,
                                       "; ".join(f"{f}: {w}" for f, w in bad.items()) or "labels match"))
                if bad:
                    return Decision(loan.loan_id, "REFER", None, None, trace)
        elif any(fields[f].value is None for f in REQUIRED_FIELDS):
            trace.append(self._hit("PROV-001", False, "missing value"))
            return Decision(loan.loan_id, "REFER", None, None, trace)

        v = {f: fields[f].value for f in REQUIRED_FIELDS}
        try:
            pay = date.fromisoformat(str(v["pay_date"]))
            hire = date.fromisoformat(str(v["hire_date"]))
        except ValueError as e:
            trace.append(self._hit("PROV-001", False, f"unparseable date: {e}"))
            return Decision(loan.loan_id, "REFER", None, None, trace)

        # DOC-001
        age = (loan.application_date - pay).days
        ok = 0 <= age <= self.r["DOC-001"]["max_days"]
        trace.append(self._hit("DOC-001", ok, f"paystub age {age} days"))
        refer |= not ok

        # EMP-001
        tenure = (loan.application_date - hire).days / 30.44
        ok = tenure >= self.r["EMP-001"]["min_months"]
        trace.append(self._hit("EMP-001", ok, f"tenure {tenure:.1f} months"))
        refer |= not ok

        # INC-001
        periods = self.r["INC-001"]["periods_per_year"].get(str(v["pay_frequency"]).lower())
        if periods is None:
            trace.append(self._hit("INC-001", False, f"unknown pay frequency {v['pay_frequency']!r}"))
            return Decision(loan.loan_id, "REFER", None, None, trace)
        base_m = float(v["base_pay_period"]) * periods / 12
        trace.append(self._hit("INC-001", True, f"base monthly {base_m:,.2f}"))

        # INC-002
        ytd, p1, p2 = (float(v[k]) for k in ("ytd_variable", "var_prior1", "var_prior2"))
        m = ytd_months(pay)
        var_m = 0.0
        if ytd == p1 == p2 == 0:
            detail = "no variable income"
        else:
            hist = (m if ytd > 0 else 0) + (12 if p1 > 0 else 0) + (12 if p1 > 0 and p2 > 0 else 0)
            if hist < self.r["INC-002"]["min_history_months"] or p1 == 0:
                detail = f"variable history {hist:.1f} months: excluded"
            elif ytd / m * 12 < p1:
                var_m = ytd / m
                detail = f"declining: use current rate {var_m:,.2f}/mo"
            else:
                var_m = (ytd + p1 + p2) / hist
                detail = f"{hist:.1f}-month average {var_m:,.2f}/mo"
        trace.append(self._hit("INC-002", True, detail))

        income = base_m + var_m
        dti = loan.monthly_obligations / income if income > 0 else float("inf")
        d = self.r["DTI-001"]
        if dti <= d["max_dti_standard"]:
            outcome, ok, note = "ELIGIBLE", True, "within standard ceiling"
        elif dti <= d["max_dti_with_factors"]:
            factors = loan.credit_score >= d["factor_min_credit_score"] and loan.reserves_months >= d["factor_min_reserves_months"]
            outcome, ok = ("ELIGIBLE", True) if factors else ("INELIGIBLE", False)
            note = "compensating factors met" if factors else "compensating factors not met"
        else:
            outcome, ok, note = "INELIGIBLE", False, "above maximum"
        trace.append(self._hit("DTI-001", ok, f"DTI {dti:.3f}: {note}"))

        if refer:
            outcome = "REFER"
        return Decision(loan.loan_id, outcome, round(income, 2), round(dti, 4), trace)


def truth_fields(loan: LoanFile) -> dict[str, Extracted]:
    return {f: Extracted(f, loan.truth[f], None, "truth") for f in REQUIRED_FIELDS}
