"""python -m sgfl run --n 3000 --extractor llm_sim --out out"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .engine import RuleEngine, truth_fields
from .extract import get_extractor
from .fairness import POLICY, drivers, evaluate
from .synth import generate

ATTRS = ["group", "geo", "income_band"]


def run(n: int, seed: int, extractor_name: str, out: Path, label_check: bool = True) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    loans = generate(n, seed)
    engine, extractor = RuleEngine(label_check=label_check), get_extractor(extractor_name, seed=seed + 1)

    rows = []
    with (out / "audit.jsonl").open("w", encoding="utf-8") as audit:
        for loan in loans:
            gold = engine.decide(loan, truth_fields(loan), verify=False)
            fields = extractor.extract(loan)
            pipe = engine.decide(loan, fields)
            failed = [h for h in pipe.trace if not h.passed]
            silent = (pipe.outcome != "REFER" and pipe.qualifying_income is not None
                      and gold.qualifying_income is not None
                      and abs(pipe.qualifying_income - gold.qualifying_income) > 1.0)
            rows.append({
                "loan_id": loan.loan_id, **loan.demographics,
                "doc_quality": loan.pages[0].quality, "layout": loan.pages[0].layout,
                "gold_outcome": gold.outcome, "pipe_outcome": pipe.outcome,
                "gold_income": gold.qualifying_income, "pipe_income": pipe.qualifying_income,
                "gold_dti": gold.dti, "pipe_dti": pipe.dti,
                "refer_reason": failed[0].rule_id if pipe.outcome == "REFER" and failed else "",
                "silent_error": int(silent),
            })
            audit.write(json.dumps({
                "loan_id": loan.loan_id, "extractor": extractor.name,
                "fields": {k: {"value": e.value, "note": e.note,
                               "provenance": asdict(e.provenance) if e.provenance else None}
                           for k, e in fields.items()},
                "decision": pipe.outcome, "income": pipe.qualifying_income, "dti": pipe.dti,
                "trace": [asdict(h) for h in pipe.trace],
            }) + "\n")

    with (out / "decisions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    report = evaluate(rows, ATTRS, POLICY)
    report["meta"] = {"n": n, "seed": seed, "extractor": extractor.name, "label_check": label_check,
                      "built": datetime.now().isoformat(timespec="seconds")}
    report["drivers_by_group"] = {"|".join(k): v for k, v in drivers(rows, "group").items()}
    (out / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out / "fairness_report.md").write_text(render_md(report, rows), encoding="utf-8")
    return report


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def render_md(rep: dict, rows: list[dict]) -> str:
    m = rep["meta"]
    agree = sum(r["gold_outcome"] == r["pipe_outcome"] for r in rows) / len(rows)
    lines = [
        "# Selling Guide Rules x Fair Lending - Release Gate Report", "",
        f"- Extractor: `{m['extractor']}` | PROV-002 label check: {'on' if m['label_check'] else 'off'} | loans: {m['n']} | seed: {m['seed']} | built: {m['built']}",
        f"- Overall pipeline-vs-gold agreement: {pct(agree)}",
        f"- **Gate: {'PASS' if rep['passed'] else 'FAIL'}** ({len(rep['gate_failures'])} failures)", "",
        "Gold = same rule engine on true values. AIR = eligible rate / best group's eligible rate.",
        "AIR drop = disparity added by the AI pipeline, not by applicant profiles.", "",
    ]
    for attr, block in rep["attributes"].items():
        lines += [f"## By `{attr}` (reference: {block['reference_group']})", "",
                  "| group | n | gold elig | pipe elig (95% CI) | AIR gold | AIR pipe | AIR drop | refer | p(refer) | agree | wrongful denial | silent error |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for g, r in block["groups"].items():
            lo, hi = r["pipe_eligible_ci95"]
            lines.append(
                f"| {g} | {r['n']} | {pct(r['gold_eligible_rate'])} | {pct(r['pipe_eligible_rate'])} ({pct(lo)}-{pct(hi)}) "
                f"| {r['air_gold']:.3f} | {r['air_pipeline']:.3f} | {r['air_drop']:+.3f} | {pct(r['refer_rate'])} "
                f"| {r['refer_p_vs_ref']:.3g} | {pct(r['agreement'])} | {pct(r['wrongful_denial_rate'])} "
                f"| {pct(r['silent_income_error_rate'])} |")
        lines.append("")
    lines += ["## Gate failures", ""]
    lines += [f"- `{f['attribute']}={f['group']}` {f['check']} ({f['metric']}={f['value']})"
              for f in rep["gate_failures"]] or ["- none"]
    lines += ["", "## Drivers (group | doc quality | layout)", "",
              "| stratum | n | provenance-refer rate | silent error rate |", "|---|---|---|---|"]
    for k, v in rep["drivers_by_group"].items():
        lines.append(f"| {k} | {v['n']} | {pct(v['prov_refer_rate'])} | {pct(v['silent_error_rate'])} |")
    lines += ["", "Policy thresholds: `" + json.dumps(rep["policy"]) + "`", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sgfl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="generate synthetic files, extract, decide, evaluate fairness")
    r.add_argument("--n", type=int, default=3000)
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--extractor", choices=["regex", "llm_sim"], default="llm_sim")
    r.add_argument("--out", type=Path, default=Path("out"))
    r.add_argument("--no-label-check", action="store_true", help="disable PROV-002 (baseline comparison)")
    a = ap.parse_args(argv)
    rep = run(a.n, a.seed, a.extractor, a.out, label_check=not a.no_label_check)
    print(f"gate={'PASS' if rep['passed'] else 'FAIL'} failures={len(rep['gate_failures'])} -> {a.out / 'fairness_report.md'}")
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
