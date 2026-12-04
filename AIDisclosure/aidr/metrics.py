from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .audit import AuditLog
from .review import lender_state, reconstruct

RISK = {"GAP", "REVIEW"}


def lenders(log: AuditLog) -> list[str]:
    return sorted({e["lender"] for e in log.events() if e["type"] == "review_started"})


def compute(log: AuditLog, truth_path: Path | None = None) -> dict:
    events = log.events()
    ls = lenders(log)
    states = {l: lender_state(log, l, events) for l in ls}
    decided = [l for l in ls if states[l].get("determination")]
    recon = {l: reconstruct(log, l) for l in decided}
    out = {"chain": log.verify_chain(), "lenders": len(ls), "determinations": len(decided),
           "reconstructable": sum(r["reconstructable"] for r in recon.values()),
           "reconstructable_rate": (sum(r["reconstructable"] for r in recon.values()) / len(decided)) if decided else None,
           "not_reconstructable": {l: next(s["step"] for s in r["steps"] if not s["ok"])
                                   for l, r in recon.items() if not r["reconstructable"]}}
    if truth_path and Path(truth_path).exists():
        truth = json.loads(Path(truth_path).read_text(encoding="utf-8"))
        c = Counter()
        for l in ls:
            for f in states[l]["check"]["findings"]:
                t, a = truth.get(f["id"]), f["status"]
                if t is None:
                    continue
                c["n"] += 1
                c["exact"] += t == a
                c["missed_risk"] += t in RISK and a == "PASS"
                c["false_gap"] += t in ("PASS", "N/A") and a == "GAP"
                c["routed_to_human"] += a == "REVIEW" and t not in RISK
                c["true_risk"] += t in RISK
        out["agent_vs_truth"] = {**c, "exact_rate": c["exact"] / max(1, c["n"]),
                                 "missed_risk_rate": c["missed_risk"] / max(1, c["true_risk"])}
    return out
