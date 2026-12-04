"""Cross-lender pattern detectors -> cases -> ranking. The agent ranks and drafts; it never decides."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from .models import CONFIRMED, Fact, Loan, parse_date

WEIGHTS = {"SHARED_EMPLOYER": 3.0, "MULTI_PRIMARY": 1.5, "MULTI_PRIMARY_3PLUS": 4.0,
           "APPRAISAL_OUTLIER": 2.5, "DUPLICATE_PAYSTUB": 3.0}
LARGE_EMPLOYER_LOANS = 20     # employers this common make identical pay scales plausible
APPRAISAL_RATIO = 1.15


@dataclass
class Finding:
    detector: str
    key: str
    loan_ids: list[str]
    lenders: list[str]
    strength: float
    weight: float
    summary: str
    evidence_fields: tuple[str, ...]


@dataclass
class Case:
    case_id: str
    loan_ids: list[str]
    lenders: list[str]
    findings: list[Finding]
    score: float
    evidence: list[Fact] = field(default_factory=list)
    cross_lender_only: bool = False

    @property
    def unverified(self) -> list[Fact]:
        return [f for f in self.evidence if f.status != CONFIRMED]

    @property
    def evidence_complete(self) -> bool:
        return not self.unverified


def digits(s) -> str:
    return re.sub(r"\D", "", str(s))


def norm(s) -> str:
    return re.sub(r"\s+", " ", str(s).lower()).strip()


def _lenders(ls: list[Loan]) -> list[str]:
    return sorted({l.lender for l in ls})


def shared_employer(loans: list[Loan], min_lenders: int = 3, min_loans: int = 3) -> list[Finding]:
    groups: dict[str, list[Loan]] = defaultdict(list)
    for l in loans:
        ph = l.v("employer_phone")
        if ph and l.v("employer_in_registry") is False:
            groups[digits(ph)].append(l)
    out = []
    for key, ls in groups.items():
        lenders = _lenders(ls)
        if len(ls) >= min_loans and len(lenders) >= min_lenders:
            out.append(Finding("SHARED_EMPLOYER", key, [l.loan_id for l in ls], lenders, len(ls), WEIGHTS["SHARED_EMPLOYER"],
                               f"Employer phone {ls[0].v('employer_phone')} ({ls[0].v('employer')}) on {len(ls)} loans at "
                               f"{len(lenders)} lenders; employer not in verification registry.",
                               ("employer", "employer_phone", "employer_in_registry", "lender")))
    return out


def multi_primary(loans: list[Loan], window_days: int = 365) -> list[Finding]:
    groups: dict[str, list[Loan]] = defaultdict(list)
    for l in loans:
        if l.v("borrower_id") and l.v("occupancy") == "Primary Residence" and parse_date(l.v("app_date")):
            groups[l.v("borrower_id")].append(l)
    out = []
    for b, ls in groups.items():
        ls.sort(key=lambda l: parse_date(l.v("app_date")))
        best: list[Loan] = []
        for i, a in enumerate(ls):
            end = parse_date(a.v("app_date")) + timedelta(days=window_days)
            win = [x for x in ls[i:] if parse_date(x.v("app_date")) <= end]
            if len({norm(x.v("property")) for x in win if x.v("property")}) > \
               len({norm(x.v("property")) for x in best if x.v("property")}):
                best = win
        props = {norm(x.v("property")) for x in best if x.v("property")}
        if len(props) >= 2:
            span = (parse_date(best[-1].v("app_date")) - parse_date(best[0].v("app_date"))).days
            det = "MULTI_PRIMARY_3PLUS" if len(props) >= 3 else "MULTI_PRIMARY"
            out.append(Finding(det, b, [x.loan_id for x in best], _lenders(best), len(props), WEIGHTS[det],
                               f"Borrower {b} claimed {len(props)} different primary residences within {span} days "
                               f"at {len(_lenders(best))} lenders.",
                               ("borrower_id", "occupancy", "property", "app_date", "lender")))
    return out


def appraisal_outlier(loans: list[Loan], min_loans: int = 3) -> list[Finding]:
    groups: dict[str, list[Loan]] = defaultdict(list)
    for l in loans:
        a, avm, lic = l.v("appraised_value"), l.v("avm_value"), l.v("appraiser")
        if a and avm and lic and a / avm > APPRAISAL_RATIO:
            groups[lic].append(l)
    out = []
    for lic, ls in groups.items():
        if len(ls) >= min_loans:
            ratio = sum(l.v("appraised_value") / l.v("avm_value") for l in ls) / len(ls)
            out.append(Finding("APPRAISAL_OUTLIER", lic, [l.loan_id for l in ls], _lenders(ls), len(ls),
                               WEIGHTS["APPRAISAL_OUTLIER"],
                               f"Appraiser {lic}: {len(ls)} appraisals > {APPRAISAL_RATIO:.0%} of AVM "
                               f"(mean {ratio:.2f}x) at {len(_lenders(ls))} lenders.",
                               ("appraiser", "appraised_value", "avm_value", "lender")))
    return out


def duplicate_paystub(loans: list[Loan], employer_counts: dict[str, int]) -> list[Finding]:
    groups: dict[tuple, list[Loan]] = defaultdict(list)
    for l in loans:
        k = (norm(l.v("employer")), l.v("pay_date"), l.v("base_pay"), l.v("ytd_gross"))
        if all(x is not None for x in k) and l.v("borrower_id"):
            groups[k].append(l)
    out = []
    for k, ls in groups.items():
        if len({l.v("borrower_id") for l in ls}) < 2:
            continue
        large = employer_counts.get(k[0], 0) >= LARGE_EMPLOYER_LOANS
        w = WEIGHTS["DUPLICATE_PAYSTUB"] * (0.3 if large else 1.0)
        note = " Large employer: shared pay scale is plausible." if large else ""
        out.append(Finding("DUPLICATE_PAYSTUB", "|".join(map(str, k)), [l.loan_id for l in ls], _lenders(ls), len(ls), w,
                           f"{len(ls)} different borrowers submitted paystubs from {ls[0].v('employer')} with identical "
                           f"pay date, base pay and YTD gross.{note}",
                           ("borrower_id", "employer", "pay_date", "base_pay", "ytd_gross", "lender")))
    return out


def run_detectors(loans: list[Loan], employer_counts: dict[str, int], single_lender: bool = False) -> list[Finding]:
    return (shared_employer(loans, min_lenders=1 if single_lender else 3)
            + multi_primary(loans) + appraisal_outlier(loans) + duplicate_paystub(loans, employer_counts))


def build_cases(loans: list[Loan]) -> list[Case]:
    by_id = {l.loan_id: l for l in loans}
    employer_counts: dict[str, int] = defaultdict(int)
    for l in loans:
        if l.v("employer"):
            employer_counts[norm(l.v("employer"))] += 1

    findings = run_detectors(loans, employer_counts)

    # Data isolation check: which patterns would any single lender have seen on its own?
    per_lender: dict[str, list[Loan]] = defaultdict(list)
    for l in loans:
        per_lender[l.lender].append(l)
    local_keys = {(f.detector.replace("_3PLUS", ""), f.key)
                  for ls in per_lender.values() for f in run_detectors(ls, employer_counts, single_lender=True)}

    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in findings:
        for lid in f.loan_ids[1:]:
            parent[find(lid)] = find(f.loan_ids[0])
        find(f.loan_ids[0])
    clusters: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        clusters[find(f.loan_ids[0])].append(f)

    cases = []
    for fs in clusters.values():
        lids = sorted({lid for f in fs for lid in f.loan_ids})
        lenders = sorted({by_id[l].lender for l in lids})
        score = sum(f.weight * (1 + math.log(f.strength)) for f in fs) * (1 + 0.15 * (len(lenders) - 1))
        seen, evidence = set(), []
        for f in fs:
            for lid in f.loan_ids:
                for name in f.evidence_fields:
                    if (lid, name) not in seen:
                        seen.add((lid, name))
                        evidence.append(by_id[lid].facts[name])
        local = any((f.detector.replace("_3PLUS", ""), f.key) in local_keys for f in fs)
        cases.append(Case("", lids, lenders, fs, round(score, 2), evidence, cross_lender_only=not local))
    cases.sort(key=lambda c: (-c.score, c.loan_ids[0]))
    for i, c in enumerate(cases, 1):
        c.case_id = f"CASE-{i:03d}"
    return cases


def draft_narrative(c: Case) -> str:
    lines = [f"{len(c.loan_ids)} loans across {len(c.lenders)} lenders ({', '.join(c.lenders)})."]
    lines += [f"- {f.summary}" for f in c.findings]
    if c.cross_lender_only:
        lines.append("No single lender could see this pattern in its own data.")
    if c.unverified:
        lines.append(f"{len(c.unverified)} supporting facts are not confirmed against source; verify before deciding.")
    lines.append("Agent draft. The decision rests with the investigator.")
    return "\n".join(lines)
