"""Static release-gate dashboard (GitHub Pages): three pipeline configurations side by side,
plus a loan explorer with rule traces and provenance spans."""
from __future__ import annotations

import json
import math
import random
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .cli import execute
from .engine import load_rules

TEMPLATE = Path(__file__).resolve().parent.parent / "app" / "template.html"
CONFIGS = [
    ("regex", "regex", True, "Reference reader (regex)"),
    ("prov1", "llm_sim", False, "LLM sim · PROV-001 only"),
    ("prov12", "llm_sim", True, "LLM sim · PROV-001 + PROV-002"),
]


def overall(rows: list[dict], report: dict) -> dict:
    n = len(rows)
    gold_elig = [r for r in rows if r["gold_outcome"] == "ELIGIBLE"]
    drops = [g["air_drop"] for a in report["attributes"].values() for g in a["groups"].values()]
    decided = [r for r in rows if r["pipe_outcome"] != "REFER"]
    return {"agreement": sum(r["gold_outcome"] == r["pipe_outcome"] for r in rows) / n,
            "auto_decision_rate": len(decided) / n,
            "decision_accuracy": sum(r["gold_outcome"] == r["pipe_outcome"] for r in decided) / max(1, len(decided)),
            "safety_failures": report["failures_by_kind"]["safety"],
            "equity_failures": report["failures_by_kind"]["equity"],
            "refer_rate": sum(r["pipe_outcome"] == "REFER" for r in rows) / n,
            "silent_error_rate": sum(r["silent_error"] for r in rows) / n,
            "wrongful_denial_rate": sum(r["pipe_outcome"] == "INELIGIBLE" for r in gold_elig) / max(1, len(gold_elig)),
            "max_air_drop": max(drops) if drops else 0.0,
            "gate_failures": len(report["gate_failures"]), "passed": report["passed"]}


def _finite(x):
    """JSON has no Infinity/NaN (e.g. DTI with zero income): emit null instead."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite(v) for v in x]
    return x


def build_site(out: Path, n: int = 3000, seed: int = 7, sample_agree: int = 150) -> dict:
    runs, loans = {}, None
    for key, ex, label_check, label in CONFIGS:
        ls, rows, audits, report = execute(n, seed, ex, label_check)
        loans = loans or ls
        runs[key] = {"label": label, "rows": rows, "audits": {a["loan_id"]: a for a in audits}, "report": report}

    by_id = {l.loan_id: l for l in loans}
    disagree = sorted({r["loan_id"] for k in runs for r in runs[k]["rows"] if r["gold_outcome"] != r["pipe_outcome"]})
    rest = [l.loan_id for l in loans if l.loan_id not in set(disagree)]
    sample = sorted(set(disagree) | set(random.Random(seed).sample(rest, min(sample_agree, len(rest)))))
    row_of = {k: {r["loan_id"]: r for r in runs[k]["rows"]} for k in runs}

    explorer = []
    for lid in sample:
        l = by_id[lid]
        gold = runs["regex"]["audits"][lid]["gold"]
        explorer.append({
            "loan_id": lid, **l.demographics, "application_date": l.application_date.isoformat(),
            "monthly_obligations": l.monthly_obligations, "credit_score": l.credit_score,
            "reserves_months": l.reserves_months, "truth": l.truth,
            "pages": [asdict(p) for p in l.pages], "gold": gold,
            "runs": {k: {kk: runs[k]["audits"][lid][kk] for kk in ("decision", "income", "dti", "trace", "fields")}
                     | {"silent_error": row_of[k][lid]["silent_error"]} for k in runs},
        })

    data = {"built": datetime.now().isoformat(timespec="seconds"), "n": n, "seed": seed,
            "rules": load_rules(),
            "configs": [{"key": k, "label": runs[k]["label"], "report": runs[k]["report"],
                         "overall": overall(runs[k]["rows"], runs[k]["report"])} for k, *_ in CONFIGS],
            "sample": {"loans": len(explorer), "disagreements": len(disagree)},
            "loans": explorer}
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(_finite(data), default=str, allow_nan=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload)
    (out / "index.html").write_text(html, encoding="utf-8")
    return {k["key"]: k["overall"] for k in data["configs"]} | {"explorer_loans": len(explorer)}
