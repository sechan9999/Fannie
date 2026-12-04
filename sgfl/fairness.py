"""Subgroup evaluation. Key idea: compare pipeline decisions with decisions the same rules make
on true values (gold). Gold disparity comes from applicant profiles; the gap between pipeline
and gold is disparity the AI pipeline itself introduced."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

POLICY = {
    "min_group_n": 30,
    "max_air_drop": 0.05,             # pipeline AIR may not fall more than this below gold AIR
    "max_wrongful_denial_gap": 0.02,  # gold ELIGIBLE -> pipeline INELIGIBLE, gap vs best group
    "max_refer_gap": 0.05,            # extra manual-review burden vs best group
    "min_decision_accuracy": 0.995,   # of loans the pipeline decided itself (not REFER), share matching gold
}
# Which failures are safety regressions (a wrong automatic decision) and which are equity / throughput
# regressions (more manual review, or AI-added disparity). Agreement (REFER counted as a miss) is
# reported but not gated: it mixes a safe hold with a wrong decision.
CHECK_KIND = {"decision_accuracy": "safety", "wrongful_denial_gap": "safety",
              "air_drop": "equity", "refer_gap": "equity"}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def two_prop_p(k1: int, n1: int, k2: int, n2: int) -> float:
    if min(n1, n2) == 0:
        return 1.0
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = abs(k1 / n1 - k2 / n2) / se
    return math.erfc(z / math.sqrt(2))


@dataclass
class GroupStats:
    n: int = 0
    gold_elig: int = 0
    pipe_elig: int = 0
    pipe_refer: int = 0
    agree: int = 0
    decided: int = 0              # pipeline outcome is not REFER
    decided_correct: int = 0
    gold_elig_base: int = 0       # denominator for wrongful denial
    wrongful_denial: int = 0
    wrongful_approval: int = 0
    silent_error: int = 0         # passed provenance but income differs from gold

    def rate(self, k: str, base: str = "n") -> float:
        d = getattr(self, base)
        return getattr(self, k) / d if d else 0.0


def evaluate(rows: list[dict], attrs: list[str], policy: dict = POLICY) -> dict:
    """rows: dicts with demographics, gold_outcome, pipe_outcome, gold_income, pipe_income."""
    report = {"policy": policy, "attributes": {}, "gate_failures": []}
    for attr in attrs:
        stats: dict[str, GroupStats] = defaultdict(GroupStats)
        for r in rows:
            s = stats[r[attr]]
            s.n += 1
            g, p = r["gold_outcome"], r["pipe_outcome"]
            s.gold_elig += g == "ELIGIBLE"
            s.pipe_elig += p == "ELIGIBLE"
            s.pipe_refer += p == "REFER"
            s.agree += g == p
            if p != "REFER":
                s.decided += 1
                s.decided_correct += g == p
            if g == "ELIGIBLE":
                s.gold_elig_base += 1
                s.wrongful_denial += p == "INELIGIBLE"
            s.wrongful_approval += g != "ELIGIBLE" and p == "ELIGIBLE"
            if p != "REFER" and r["pipe_income"] is not None and r["gold_income"] is not None:
                s.silent_error += abs(r["pipe_income"] - r["gold_income"]) > 1.0

        groups = {k: v for k, v in sorted(stats.items()) if v.n >= policy["min_group_n"]}
        if not groups:
            continue
        best_gold = max(v.rate("gold_elig") for v in groups.values()) or 1e-9
        best_pipe = max(v.rate("pipe_elig") for v in groups.values()) or 1e-9
        min_wd = min(v.rate("wrongful_denial", "gold_elig_base") for v in groups.values())
        min_ref = min(v.rate("pipe_refer") for v in groups.values())
        ref_group = max(groups, key=lambda k: groups[k].n)
        R = groups[ref_group]

        table = {}
        for name, s in groups.items():
            air_gold = s.rate("gold_elig") / best_gold
            air_pipe = s.rate("pipe_elig") / best_pipe
            row = {
                "n": s.n,
                "gold_eligible_rate": s.rate("gold_elig"),
                "pipe_eligible_rate": s.rate("pipe_elig"),
                "pipe_eligible_ci95": wilson(s.pipe_elig, s.n),
                "air_gold": air_gold,
                "air_pipeline": air_pipe,
                "air_drop": air_gold - air_pipe,
                "refer_rate": s.rate("pipe_refer"),
                "refer_p_vs_ref": two_prop_p(s.pipe_refer, s.n, R.pipe_refer, R.n),
                "agreement": s.rate("agree"),
                "auto_decision_rate": s.rate("decided"),
                "decision_accuracy": s.rate("decided_correct", "decided") if s.decided else 1.0,
                "wrongful_denial_rate": s.rate("wrongful_denial", "gold_elig_base"),
                "wrongful_approval_rate": s.rate("wrongful_approval"),
                "silent_income_error_rate": s.rate("silent_error"),
            }
            table[name] = row
            checks = [
                ("air_drop", "air_drop", row["air_drop"] > policy["max_air_drop"]),
                ("wrongful_denial_gap", "wrongful_denial_rate",
                 row["wrongful_denial_rate"] - min_wd > policy["max_wrongful_denial_gap"]),
                ("refer_gap", "refer_rate", row["refer_rate"] - min_ref > policy["max_refer_gap"]),
                ("decision_accuracy", "decision_accuracy",
                 row["decision_accuracy"] < policy["min_decision_accuracy"]),
            ]
            for check, metric, failed in checks:
                if failed:
                    report["gate_failures"].append({"attribute": attr, "group": name, "check": check,
                                                    "kind": CHECK_KIND[check], "metric": metric,
                                                    "value": round(row[metric], 4)})
        report["attributes"][attr] = {"reference_group": ref_group, "groups": table}
    kinds = [f["kind"] for f in report["gate_failures"]]
    report["failures_by_kind"] = {k: kinds.count(k) for k in ("safety", "equity")}
    report["passed"] = not report["gate_failures"]
    return report


def drivers(rows: list[dict], attr: str) -> dict:
    """Refer and silent-error rates by (group, doc quality, layout): where the disparity comes from."""
    acc: dict[tuple, list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        k = (r[attr], r["doc_quality"], r["layout"])
        acc[k][0] += 1
        acc[k][1] += r["pipe_outcome"] == "REFER" and r["refer_reason"].startswith("PROV")
        acc[k][2] += r["silent_error"]
    return {k: {"n": n, "prov_refer_rate": a / n, "silent_error_rate": b / n} for k, (n, a, b) in sorted(acc.items())}
