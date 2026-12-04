"""Extractors propose values with provenance. They never decide eligibility.

- RegexExtractor: deterministic reference reader.
- NoisyLLMSimulator: reproduces realistic LLM failure modes, with rates that depend on
  document quality and payroll layout (the mechanism behind group disparities).
- LLMExtractor: model-agnostic adapter; pass any `complete(prompt) -> str` callable.
"""
from __future__ import annotations

import json
import random
import re
from typing import Callable, Optional

from .models import NUMERIC_FIELDS, REQUIRED_FIELDS, Extracted, LoanFile, Page, Provenance

MONEY = r"(\$[\d,]+\.\d{2})"
PATTERNS: dict[str, list[tuple[str, str]]] = {
    "pay_date":        [("paystub", r"Pay Date: (\d{4}-\d{2}-\d{2})"), ("paystub", r"Check Dt (\d{4}-\d{2}-\d{2})")],
    "hire_date":       [("paystub", r"Hire Date: (\d{4}-\d{2}-\d{2})"), ("paystub", r"Start Dt (\d{4}-\d{2}-\d{2})")],
    "pay_frequency":   [("paystub", r"Pay Frequency: (\w+)"), ("paystub", r"Freq (\w+)")],
    "base_pay_period": [("paystub", r"Base Pay \(this period\): " + MONEY), ("paystub", r"Regular Earnings " + MONEY)],
    "ytd_variable":    [("paystub", r"YTD Overtime/Bonus: " + MONEY), ("paystub", r"Premium/Incentive YTD " + MONEY)],
    "var_prior1":      [("voe", r"Prior Year Overtime/Bonus \(\d{4}\): " + MONEY)],
    "var_prior2":      [("voe", r"Two Years Prior Overtime/Bonus \(\d{4}\): " + MONEY)],
}


def parse_money(s: str) -> float:
    return float(s.replace("$", "").replace(",", ""))


def _prov(page: Page, m: re.Match) -> Provenance:
    return Provenance(page.doc_id, page.page, m.start(), m.end(), m.group(0))


class RegexExtractor:
    name = "regex"

    def extract_field(self, loan: LoanFile, fname: str) -> tuple[Extracted, Optional[Page]]:
        for doc_type, pat in PATTERNS[fname]:
            for page in loan.pages:
                if page.doc_type != doc_type:
                    continue
                m = re.search(pat, page.text)
                if m:
                    raw = m.group(1)
                    val = parse_money(raw) if fname in NUMERIC_FIELDS else raw
                    return Extracted(fname, val, _prov(page, m), self.name), page
        return Extracted(fname, None, None, self.name, "not found"), None

    def extract(self, loan: LoanFile) -> dict[str, Extracted]:
        return {f: self.extract_field(loan, f)[0] for f in REQUIRED_FIELDS}


class NoisyLLMSimulator(RegexExtractor):
    """Failure modes:
    misread   - digit error; quote stays true to the page  -> caught by PROV-001
    drop_cite - value returned with no citation            -> caught by PROV-001
    confuse   - picks another real number on the same page -> passes PROV-001, silently wrong
    """
    name = "llm_sim"

    def __init__(self, seed: int = 11, rates: Optional[dict] = None):
        self.rng = random.Random(seed)
        self.rates = rates or {
            ("scan", "misread"): 0.05, ("scan", "drop_cite"): 0.02,
            ("digital", "misread"): 0.003, ("digital", "drop_cite"): 0.003,
            ("B", "confuse"): 0.04, ("A", "confuse"): 0.004, ("voe", "confuse"): 0.01,
        }

    def extract_field(self, loan, fname):
        ex, page = super().extract_field(loan, fname)
        if page is None or fname not in NUMERIC_FIELDS:
            return ex, page
        r = self.rng.random
        if r() < self.rates.get((page.layout, "confuse"), 0):
            others = [m for m in re.finditer(r"[^\n]*?" + MONEY, page.text) if m.start() != ex.provenance.start]
            if others:
                m = self.rng.choice(others)
                return Extracted(fname, parse_money(m.group(1)), _prov(page, m), self.name, "confuse"), page
        if r() < self.rates.get((page.quality, "misread"), 0) and ex.value:
            digits = list(f"{ex.value:.2f}")
            idx = self.rng.choice([i for i, c in enumerate(digits) if c.isdigit()])
            digits[idx] = str((int(digits[idx]) + self.rng.randint(1, 9)) % 10)
            return Extracted(fname, float("".join(digits)), ex.provenance, self.name, "misread"), page
        if r() < self.rates.get((page.quality, "drop_cite"), 0):
            return Extracted(fname, ex.value, None, self.name, "drop_cite"), page
        return Extracted(fname, ex.value, ex.provenance, self.name), page


PROMPT = """Extract the field "{field}" from the document page below.
Return JSON only: {{"value": <number or string or null>, "quote": "<exact line copied from the page>"}}.
If the field is absent, return {{"value": null, "quote": ""}}. Do not compute or infer.

[doc_id={doc_id} page={page}]
{text}"""


class LLMExtractor:
    """Model-agnostic. The quote is located in the page text by the code, not trusted from the model."""
    name = "llm"

    def __init__(self, complete: Callable[[str], str], model_label: str = "llm"):
        self.complete = complete
        self.name = model_label

    def extract(self, loan: LoanFile) -> dict[str, Extracted]:
        out = {}
        for fname in REQUIRED_FIELDS:
            doc_type = PATTERNS[fname][0][0]
            result = Extracted(fname, None, None, self.name, "not found")
            for page in (p for p in loan.pages if p.doc_type == doc_type):
                try:
                    resp = json.loads(self.complete(PROMPT.format(field=fname, doc_id=page.doc_id,
                                                                  page=page.page, text=page.text)))
                except (json.JSONDecodeError, TypeError) as e:
                    result = Extracted(fname, None, None, self.name, f"bad json: {e}")
                    continue
                val, quote = resp.get("value"), (resp.get("quote") or "").strip()
                if val is None:
                    continue
                if fname in NUMERIC_FIELDS and isinstance(val, str):
                    try:
                        val = parse_money(val)
                    except ValueError:
                        pass
                pos = page.text.find(quote) if quote else -1
                prov = Provenance(page.doc_id, page.page, pos, pos + len(quote), quote) if pos >= 0 else None
                result = Extracted(fname, val, prov, self.name, "" if prov else "quote not on page")
                break
            out[fname] = result
        return out


def get_extractor(name: str, seed: int = 11):
    if name == "regex":
        return RegexExtractor()
    if name == "llm_sim":
        return NoisyLLMSimulator(seed=seed)
    raise ValueError(f"unknown extractor: {name}")
