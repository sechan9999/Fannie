"""Provenance-tracked extraction. The extractor proposes (value, quote, span); the verifier,
not the extractor, assigns CONFIRMED / ESTIMATED / UNSUPPORTED."""
from __future__ import annotations

import random
import re
from typing import Callable, Optional

from .llmjson import OpenAICompatibleClient, find_quote, parse_json_reply
from .models import CONFIRMED, ESTIMATED, UNSUPPORTED, Fact, Loan, Page

PATTERNS: dict[str, tuple[str, str]] = {
    "app_date":         ("application", r"Application Date: (\d{4}-\d{2}-\d{2})"),
    "borrower_id":      ("application", r"Borrower ID: (B-[0-9a-f]{6})"),
    "borrower_phone":   ("application", r"Borrower Phone: (\(\d{3}\) \d{3}-\d{4})"),
    "property":         ("application", r"Subject Property: ([^\n]+)"),
    "occupancy":        ("application", r"Occupancy: ([^\n]+)"),
    "loan_amount":      ("application", r"Loan Amount: (\$[\d,]+\.\d{2})"),
    "employer":         ("paystub", r"Employer: ([^\n]+)"),
    "employer_phone":   ("paystub", r"Employer Phone: (\(\d{3}\) \d{3}-\d{4})"),
    "employer_address": ("paystub", r"Employer Address: ([^\n]+)"),
    "pay_date":         ("paystub", r"Pay Date: (\d{4}-\d{2}-\d{2})"),
    "base_pay":         ("paystub", r"Base Pay \(this period\): (\$[\d,]+\.\d{2})"),
    "ytd_gross":        ("paystub", r"YTD Gross: (\$[\d,]+\.\d{2})"),
    "appraiser":        ("appraisal", r"Appraiser License: (CR-\d{5})"),
    "appraised_value":  ("appraisal", r"Appraised Value: (\$[\d,]+\.\d{2})"),
}
MONEY_FIELDS = {"loan_amount", "base_pay", "ytd_gross", "appraised_value"}
SYSTEM_SOURCES = {"avm_value": "AVM model", "employer_in_registry": "Employer verification registry",
                  "lender": "Lender delivery record"}


def parse(name: str, raw: str):
    return float(raw.replace("$", "").replace(",", "")) if name in MONEY_FIELDS else raw.strip()


def _same(name: str, a, b) -> bool:
    return abs(float(a) - float(b)) < 0.005 if name in MONEY_FIELDS else str(a) == str(b)


class SimulatedLLMExtractor:
    """Reads like a capable model, fails like one: on scans it sometimes drops the citation
    (-> ESTIMATED) or misreads a digit while quoting the right line (-> UNSUPPORTED)."""

    def __init__(self, seed: int = 11, scan_drop: float = 0.05, scan_misread: float = 0.04, digital_err: float = 0.004):
        self.r = random.Random(seed)
        self.rates = {"scan": (scan_drop, scan_misread), "digital": (digital_err, digital_err)}

    def _perturb(self, value):
        s = f"{value:.2f}" if isinstance(value, float) else str(value)
        idx = [i for i, c in enumerate(s) if c.isdigit()]
        if not idx:
            return s[::-1]
        i = self.r.choice(idx)
        s = s[:i] + str((int(s[i]) + self.r.randint(1, 9)) % 10) + s[i + 1:]
        return float(s) if isinstance(value, float) else s

    def propose(self, name: str, page: Page) -> Optional[dict]:
        m = re.search(PATTERNS[name][1], page.text)
        if not m:
            return None
        value = parse(name, m.group(1))
        prop = {"value": value, "doc_id": page.doc_id, "page": page.page,
                "start": m.start(), "end": m.end(), "quote": m.group(0)}
        drop, misread = self.rates[page.quality]
        x = self.r.random()
        if x < drop:
            prop.update(quote=None, start=None, end=None)
            if self.r.random() < 0.15:
                prop["value"] = self._perturb(value)
        elif x < drop + misread:
            prop["value"] = self._perturb(value)
        return prop


PROMPT = """Extract these fields from the {doc_type} page below: {fields}.
Return JSON only: {{"<field>": {{"value": <number, string or null>, "quote": "<the exact line copied from the page>"}}, ...}}
Use null for a field that is not on this page. Copy the quote verbatim; do not compute or infer.

[doc_id={doc_id}]
{text}"""


def _line_at(text: str, pos: int) -> str:
    s, e = text.rfind("\n", 0, pos) + 1, text.find("\n", pos)
    return text[s:e if e >= 0 else len(text)]


class LiveLLMExtractor:
    """Any `complete(prompt) -> str` model, one call per page for every field that document type carries.
    The quote is located in the page by code; a quote that appears more than once is bound to the
    occurrence on this field's labeled line, or left uncited (-> ESTIMATED) if that cannot be decided."""

    def __init__(self, complete: Callable[[str], str], label: str = "llm"):
        self.complete, self.label, self.calls = complete, label, 0
        self._page_cache: dict[str, dict] = {}

    def _read_page(self, page: Page) -> dict:
        if page.doc_id not in self._page_cache:
            names = [n for n, (d, _) in PATTERNS.items() if d == page.doc_type]
            self.calls += 1
            try:
                data = parse_json_reply(self.complete(PROMPT.format(
                    doc_type=page.doc_type, fields=", ".join(names), doc_id=page.doc_id, text=page.text)))
            except Exception:  # network or adapter failure: every field on the page stays unverified
                data = None
            self._page_cache[page.doc_id] = data if isinstance(data, dict) else {}
        return self._page_cache[page.doc_id]

    def propose(self, name: str, page: Page) -> Optional[dict]:
        item = self._read_page(page).get(name)
        if isinstance(item, (int, float, str)):
            item = {"value": item, "quote": None}
        if not isinstance(item, dict) or item.get("value") in (None, ""):
            return None
        value = item["value"]
        if name in MONEY_FIELDS and isinstance(value, str):
            try:
                value = parse(name, value)
            except ValueError:
                pass
        prop = {"value": value, "doc_id": page.doc_id, "page": page.page, "start": None, "end": None, "quote": None}
        spans = find_quote(page.text, item.get("quote") if isinstance(item.get("quote"), str) else None)
        if len(spans) > 1:
            pat = PATTERNS[name][1]
            spans = [s for s in spans if re.search(pat, _line_at(page.text, s[0]))]
            spans = spans if len(spans) == 1 else []
        if spans:
            s, e = spans[0]
            prop.update(start=s, end=e, quote=page.text[s:e])
        return prop


def live_extractor(spec: str) -> LiveLLMExtractor:
    """`oai:<model>` with env FRAUDLENS_BASE_URL, FRAUDLENS_API_KEY, FRAUDLENS_MODEL_VERSION."""
    if not spec.startswith("oai:"):
        raise ValueError(f"unknown model spec {spec!r} (use sim or oai:<model>)")
    client = OpenAICompatibleClient(spec[4:], env_prefix="FRAUDLENS")
    return LiveLLMExtractor(client.complete, f"{client.model_id}@{client.version}")


def verify(name: str, prop: dict, pages: dict[str, Page]) -> tuple[str, str]:
    if prop.get("quote") is None:
        return ESTIMATED, "no citation returned; value unverified"
    page = pages.get(prop["doc_id"])
    if page is None or page.text[prop["start"]:prop["end"]] != prop["quote"]:
        return UNSUPPORTED, "quote not found at cited location"
    doc_type, pat = PATTERNS[name]
    if page.doc_type != doc_type:
        return UNSUPPORTED, f"cited {page.doc_type}, expected {doc_type}"
    m = re.search(pat, prop["quote"])
    if not m:
        return UNSUPPORTED, "cited line lacks this field's label"
    if not _same(name, parse(name, m.group(1)), prop["value"]):
        return UNSUPPORTED, f"source says {m.group(1).strip()}"
    return CONFIRMED, ""


def extract_loan(loan: Loan, extractor: SimulatedLLMExtractor) -> None:
    pages = {p.doc_id: p for p in loan.pages}
    for name, (doc_type, _) in PATTERNS.items():
        page = next(p for p in loan.pages if p.doc_type == doc_type)
        prop = extractor.propose(name, page)
        if prop is None:
            loan.facts[name] = Fact(loan.loan_id, name, None, UNSUPPORTED, {}, "not found")
            continue
        status, note = verify(name, prop, pages)
        src = {k: prop[k] for k in ("doc_id", "page", "start", "end", "quote")} if prop["quote"] else {"doc_id": page.doc_id}
        loan.facts[name] = Fact(loan.loan_id, name, prop["value"], status, src, note)
    for name, system in SYSTEM_SOURCES.items():
        loan.facts[name] = Fact(loan.loan_id, name, loan.system[name], CONFIRMED, {"system": system})


def extract_all(loans: list[Loan], seed: int = 11, extractor=None) -> None:
    ex = extractor or SimulatedLLMExtractor(seed)
    for loan in loans:
        extract_loan(loan, ex)
