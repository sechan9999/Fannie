"""python -m aidr init | serve | verify | reconstruct LND03 | metrics"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .audit import AuditLog
from .checks import SimulatedExtractor
from .metrics import compute, lenders
from .review import lender_state, reconstruct, record_determination, record_review
from .synth import generate

# Lenders whose review ran through a vendor GenAI tool with prompt/output retention disabled
NO_RETENTION = {"LND04", "LND08"}


def init(data: Path, n: int, seed: int, simulate_reviewer: int, trust_llm: bool) -> dict:
    if data.exists():
        shutil.rmtree(data)
    (data / "disclosures").mkdir(parents=True)
    docs, truth = generate(n, seed)
    (data / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    log, ex = AuditLog(data / "audit"), SimulatedExtractor(seed=seed + 4)
    for d in docs:
        (data / "disclosures" / f"{d['lender']}.txt").write_text(d["text"], encoding="utf-8")
        from .review import run_review
        run_review(log, d["lender"], d["text"], ex, retain=d["lender"] not in NO_RETENTION, trust_llm=trust_llm)
    for l in lenders(log)[:simulate_reviewer]:
        simulated_reviewer(log, l, truth)
    return compute(log, data / "truth.json")


def simulated_reviewer(log: AuditLog, lender: str, truth: dict, actor: str = "simulated-reviewer") -> None:
    """Stands in for a human so metrics can be shown; reads the source correctly (uses truth)."""
    for f in lender_state(log, lender)["findings"]:
        if f["status"] == "REVIEW":
            t = truth.get(f["id"], "GAP")
            to = "GAP" if t == "REVIEW" else t
            reason = ("Vague wording is not sufficient evidence" if t == "REVIEW"
                      else "Checked source line in the disclosure directly")
            record_review(log, lender, f["id"], to, reason, actor)
    gaps = sum(f["status"] == "GAP" for f in lender_state(log, lender)["findings"])
    record_determination(log, lender, "DEFICIENCIES" if gaps else "SATISFACTORY",
                         f"{gaps} gap(s) after review" if gaps else "All criteria met after review", actor)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aidr")
    ap.add_argument("--data", type=Path, default=Path("data"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="synthesize disclosures and run the agent review (resets data dir)")
    i.add_argument("--n", type=int, default=10)
    i.add_argument("--seed", type=int, default=7)
    i.add_argument("--simulate-reviewer", type=int, default=7, help="lenders to decide with a simulated reviewer")
    i.add_argument("--trust-llm", action="store_true", help="skip quote verification (baseline comparison)")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8790)
    sub.add_parser("verify")
    r = sub.add_parser("reconstruct")
    r.add_argument("lender")
    sub.add_parser("metrics")
    x = sub.add_parser("export-static", help="build a serverless copy of the app (GitHub Pages)")
    x.add_argument("--out", type=Path, default=Path("site"))
    a = ap.parse_args(argv)

    if a.cmd == "init":
        m = init(a.data, a.n, a.seed, a.simulate_reviewer, a.trust_llm)
        t = m["agent_vs_truth"]
        print(f"lenders={m['lenders']} findings={t['n']} exact={t['exact_rate']:.1%} "
              f"missed_risk={t['missed_risk']}/{t['true_risk']} routed_to_human={t['routed_to_human']} false_gap={t['false_gap']}")
        print(f"determinations={m['determinations']} reconstructable={m['reconstructable']}/{m['determinations']} "
              f"failures={m['not_reconstructable']}")
        return 0
    if a.cmd == "export-static":
        from .static_export import export
        print(json.dumps(export(a.data, a.out)), f"-> {a.out / 'index.html'}")
        return 0
    if a.cmd == "serve":
        from .server import serve
        serve(a.data, a.port)
        return 0
    log = AuditLog(a.data / "audit")
    if a.cmd == "verify":
        res = log.verify_chain()
        print(json.dumps(res))
        return 0 if res["ok"] else 1
    if a.cmd == "reconstruct":
        res = reconstruct(log, a.lender)
        for s in res["steps"]:
            print(f"[{'OK' if s['ok'] else 'FAIL'}] {s['step']}  {s['detail']}")
        print("RECONSTRUCTABLE" if res["reconstructable"] else "NOT RECONSTRUCTABLE")
        return 0 if res["reconstructable"] else 1
    print(json.dumps(compute(log, a.data / "truth.json"), indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
