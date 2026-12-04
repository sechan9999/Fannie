from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Union

Value = Union[float, str]

NUMERIC_FIELDS = ("base_pay_period", "ytd_variable", "var_prior1", "var_prior2")
TEXT_FIELDS = ("pay_date", "hire_date", "pay_frequency")
REQUIRED_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS


def ytd_months(pay_date: date) -> float:
    return pay_date.month - 1 + min(pay_date.day, 30) / 30.0


@dataclass(frozen=True)
class Page:
    doc_id: str
    doc_type: str      # paystub | voe
    page: int
    text: str
    quality: str       # digital | scan
    layout: str        # A | B | voe


@dataclass(frozen=True)
class Provenance:
    doc_id: str
    page: int
    start: int
    end: int
    quote: str


@dataclass
class Extracted:
    name: str
    value: Optional[Value]
    provenance: Optional[Provenance]
    extractor: str
    note: str = ""


@dataclass
class LoanFile:
    loan_id: str
    application_date: date
    pages: list[Page]
    monthly_obligations: float   # from credit report + proposed housing payment (structured, not extracted)
    credit_score: int
    reserves_months: float
    demographics: dict[str, str]
    truth: dict[str, Value]


@dataclass
class RuleHit:
    rule_id: str
    passed: bool
    detail: str
    citation: str


@dataclass
class Decision:
    loan_id: str
    outcome: str                 # ELIGIBLE | INELIGIBLE | REFER
    qualifying_income: Optional[float]
    dti: Optional[float]
    trace: list[RuleHit] = field(default_factory=list)

    @property
    def reasons(self) -> list[str]:
        return [f"{h.rule_id}: {h.detail}" for h in self.trace if not h.passed]
