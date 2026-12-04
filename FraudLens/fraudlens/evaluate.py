"""Metrics from the research note: ungrounded-extraction rate (idea 2) and
investigator-confirmed cases / false-positive rate (idea 3). Truth labels exist only because
the data is synthetic; in production the investigator's decision is the label."""
from __future__ import annotations

from collections import Counter, defaultdict

from .detect import Case
from .models import CONFIRMED, Loan

DOC_FIELDS_EXCLUDED = {"avm_value", "employer_in_registry", "lender"}


def grounding(loans: list[Loan]) -> dict:
    by_q: dict[str, Counter] = defaultdict(Counter)
    for l in loans:
        q = l.pages[0].quality
        for f in l.facts.values():
            if f.name not in DOC_FIELDS_EXCLUDED:
                by_q[q][f.status] += 1
                by_q["all"][f.status] += 1
    return {q: {"n": sum(c.values()), "status": dict(c),
                "ungrounded_rate": 1 - c[CONFIRMED] / max(1, sum(c.values()))} for q, c in by_q.items()}


def case_truth(cases: list[Case], loans: list[Loan]) -> dict[str, dict]:
    ring = {l.loan_id: l.truth_ring for l in loans}
    out = {}
    for c in cases:
        rings = sorted({ring[x] for x in c.loan_ids if ring[x]})
        share = sum(1 for x in c.loan_ids if ring[x]) / len(c.loan_ids)
        out[c.case_id] = {"is_fraud": share >= 0.5, "fraud_share": round(share, 3), "rings": rings}
    return out


def ranking_metrics(cases: list[Case], truth: dict, loans: list[Loan], ks=(10, 20, 30)) -> dict:
    all_rings = {l.truth_ring for l in loans if l.truth_ring}
    res = {"cases": len(cases), "rings": len(all_rings)}
    for k in ks:
        top = cases[:k]
        tp = [c for c in top if truth[c.case_id]["is_fraud"]]
        found = {r for c in tp for r in truth[c.case_id]["rings"]}
        res[f"@{k}"] = {"precision": len(tp) / max(1, len(top)), "false_positive_rate": 1 - len(tp) / max(1, len(top)),
                        "ring_recall": len(found) / max(1, len(all_rings)),
                        "tp_cross_lender_only": sum(c.cross_lender_only for c in tp) / max(1, len(tp)),
                        "tp_evidence_complete": sum(c.evidence_complete for c in tp) / max(1, len(tp))}
    return res


def score_decisions(decisions: dict, truth: dict) -> dict:
    """decisions: {case_id: {"decision": "fraud"|"not_fraud"|"need_info", ...}} exported from the app."""
    cnt = Counter(d["decision"] for d in decisions.values())
    confirmed, fp = cnt["fraud"], cnt["not_fraud"]
    agree = [d["decision"] == ("fraud" if truth[cid]["is_fraud"] else "not_fraud")
             for cid, d in decisions.items() if cid in truth and d["decision"] != "need_info"]
    return {"reviewed": len(decisions), "confirmed_fraud": confirmed, "false_positive": fp,
            "need_info": cnt["need_info"],
            "false_positive_rate": fp / max(1, confirmed + fp),
            "agreement_with_synthetic_truth": sum(agree) / max(1, len(agree)) if agree else None}


def queue_metrics(cases: list[Case], truth: dict, loans: list[Loan], threshold: float) -> dict:
    """Review queue = score >= threshold; the rest is monitored (no decision required, re-scored every build)."""
    all_rings = {l.truth_ring for l in loans if l.truth_ring}
    review = [c for c in cases if c.score >= threshold]
    monitor = [c for c in cases if c.score < threshold]
    found = {r for c in review if truth[c.case_id]["is_fraud"] for r in truth[c.case_id]["rings"]}
    return {"threshold": threshold, "review_cases": len(review), "monitor_cases": len(monitor),
            "workload_reduction": len(monitor) / max(1, len(cases)),
            "review_precision": sum(truth[c.case_id]["is_fraud"] for c in review) / max(1, len(review)),
            "ring_recall_review": len(found) / max(1, len(all_rings)),
            "fraud_cases_in_monitor": sum(truth[c.case_id]["is_fraud"] for c in monitor)}
