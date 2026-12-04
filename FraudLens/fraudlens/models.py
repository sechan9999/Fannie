from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

CONFIRMED = "CONFIRMED"      # verbatim span on a source page, label and value match
ESTIMATED = "ESTIMATED"      # value proposed without a verifiable citation
UNSUPPORTED = "UNSUPPORTED"  # citation exists but contradicts the value (or label)
HUMAN_VERIFIED = "HUMAN_VERIFIED"  # set only by an investigator in the app


@dataclass(frozen=True)
class Page:
    doc_id: str
    loan_id: str
    lender: str
    doc_type: str   # application | paystub | appraisal
    page: int
    text: str
    quality: str    # digital | scan


@dataclass
class Fact:
    loan_id: str
    name: str
    value: Any
    status: str
    source: dict            # {"doc_id","page","start","end","quote"} or {"system": name}
    note: str = ""

    @property
    def usable(self) -> bool:
        return self.status in (CONFIRMED, ESTIMATED, HUMAN_VERIFIED) and self.value is not None


@dataclass
class Loan:
    loan_id: str
    lender: str
    pages: list[Page]
    system: dict[str, Any]                 # records Fannie already holds (AVM, employer registry)
    truth_ring: Optional[str] = None       # hidden label for evaluation only
    truth_type: Optional[str] = None
    facts: dict[str, Fact] = field(default_factory=dict)

    def v(self, name: str) -> Any:
        f = self.facts.get(name)
        return f.value if f and f.usable else None


def parse_date(s: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(s))
    except ValueError:
        return None
