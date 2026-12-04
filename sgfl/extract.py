"""Extractors propose values with provenance. They never decide eligibility.

- RegexExtractor: deterministic reference reader.
- NoisyLLMSimulator: reproduces realistic LLM failure modes, with rates that depend on
  document quality and payroll layout (the mechanism behind group disparities).
- LLMExtractor: model-agnostic adapter; pass any `complete(prompt) -> str` callable, or use
  `--extractor oai:<model>` with SGFL_BASE_URL / SGFL_API_KEY / SGFL_MODEL_VERSION.
"""
from __future__ import annotations

import random
import re
from typing import Callable, Optional

from .llmjson import OpenAICompatibleClient, find_quote, parse_json_reply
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


FIELD_HINTS = {
    "pay_date": "date this paycheck was paid (YYYY-MM-DD)",
    "hire_date": "employee hire / start date (YYYY-MM-DD)",
    "pay_frequency": "pay frequency word as printed (weekly, biweekly, semimonthly, monthly)",
    "base_pay_period": "base / regular pay for THIS period only, not gross or total",
    "ytd_variable": "year-to-date overtime, bonus, premium or incentive pay only",
    "var_prior1": "overtime/bonus for the prior calendar year",
    "var_prior2": "overtime/bonus for two calendar years prior",
}

PROMPT = """Extract these fields from the {doc_type} page below:
{fields}
Return JSON only: {{"<field>": {{"value": <number, string or null>, "quote": "<the exact line copied from the page>"}}, ...}}
Use null for a field that is not on this page. Copy the quote verbatim; do not compute, infer or paraphrase.

[doc_id={doc_id} page={page}]
{text}"""


def _line_at(text: str, pos: int) -> str:
    s, e = text.rfind("\n", 0, pos) + 1, text.find("\n", pos)
    return text[s:e if e >= 0 else len(text)]


def ground_quote(page: Page, fname: str, quote: Optional[str]) -> tuple[Optional[Provenance], str]:
    """Locate the model's quote in the page. Repeated quotes are resolved to the occurrence whose line
    carries this field's label; if that cannot decide, the value is left unprovenanced (fails PROV-001)."""
    spans = find_quote(page.text, quote)
    if not spans:
        return None, "quote not on page"
    if len(spans) > 1:
        labeled = [s for s in spans if any(re.search(pat, _line_at(page.text, s[0]))
                                           for d, pat in PATTERNS[fname] if d == page.doc_type)]
        if len(labeled) != 1:
            return None, f"quote occurs {len(spans)} times on page; cannot tell which"
        spans = labeled
    s, e = spans[0]
    return Provenance(page.doc_id, page.page, s, e, page.text[s:e]), ""


class LLMExtractor:
    """Model-agnostic: pass any `complete(prompt) -> str`. One call per page asks for every field that
    document type carries. The quote is located in the page text by code, never trusted from the model."""
    name = "llm"

    def __init__(self, complete: Callable[[str], str], model_label: str = "llm"):
        self.complete = complete
        self.name = model_label
        self.calls = 0

    def extract(self, loan: LoanFile) -> dict[str, Extracted]:
        out = {f: Extracted(f, None, None, self.name, "not found") for f in REQUIRED_FIELDS}
        by_type: dict[str, list[str]] = {}
        for f in REQUIRED_FIELDS:
            for d in dict.fromkeys(d for d, _ in PATTERNS[f]):
                by_type.setdefault(d, []).append(f)
        for page in loan.pages:
            want = [f for f in by_type.get(page.doc_type, []) if out[f].value is None]
            if not want:
                continue
            self.calls += 1
            prompt = PROMPT.format(doc_type=page.doc_type, doc_id=page.doc_id, page=page.page, text=page.text,
                                   fields="\n".join(f"- {f}: {FIELD_HINTS[f]}" for f in want))
            try:
                data = parse_json_reply(self.complete(prompt))
            except Exception as e:  # network or adapter failure: leave fields unprovenanced -> REFER
                data, err = None, f"model call failed: {type(e).__name__}"
            else:
                err = "unparseable reply"
            if not isinstance(data, dict):
                for f in want:
                    out[f] = Extracted(f, None, None, self.name, err)
                continue
            for f in want:
                item = data.get(f)
                if isinstance(item, (int, float, str)):
                    item = {"value": item, "quote": None}
                if not isinstance(item, dict) or item.get("value") in (None, ""):
                    continue
                val = item["value"]
                if f in NUMERIC_FIELDS and isinstance(val, str):
                    try:
                        val = parse_money(val)
                    except ValueError:
                        pass
                quote = item.get("quote") if isinstance(item.get("quote"), str) else None
                prov, note = ground_quote(page, f, quote)
                out[f] = Extracted(f, val, prov, self.name, note)
        return out


def get_extractor(name: str, seed: int = 11):
    if name == "regex":
        return RegexExtractor()
    if name == "llm_sim":
        return NoisyLLMSimulator(seed=seed)
    if name.startswith("oai:"):
        client = OpenAICompatibleClient(name[4:], env_prefix="SGFL")
        ex = LLMExtractor(client.complete, f"{client.model_id}@{client.version}")
        ex.client = client
        return ex
    raise ValueError(f"unknown extractor: {name!r} (regex, llm_sim or oai:<model>)")
