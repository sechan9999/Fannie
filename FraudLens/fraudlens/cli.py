"""python -m fraudlens build --out out
python -m fraudlens score decisions.json --truth out/truth.json"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .detect import build_cases, draft_narrative
from .evaluate import case_truth, grounding, queue_metrics, ranking_metrics, score_decisions
from .extract import extract_all, live_extractor
from .synth import generate

TEMPLATE = Path(__file__).resolve().parent.parent / "app" / "template.html"


def fact_json(f) -> dict:
    return {"loan_id": f.loan_id, "field": f.name, "value": f.value, "status": f.status,
            "note": f.note, "source": f.source}


REVIEW_THRESHOLD = 4.0   # set on synthetic data; recalibrate from investigator decisions


def build(out: Path, seed: int, n_background: int, review_threshold: float = REVIEW_THRESHOLD,
          model: str = "sim") -> dict:
    out.mkdir(parents=True, exist_ok=True)
    loans = generate(seed, n_background)
    extract_all(loans, seed + 4, None if model == "sim" else live_extractor(model))
    cases = build_cases(loans)
    truth = case_truth(cases, loans)
    metrics = {"grounding": grounding(loans), "ranking": ranking_metrics(cases, truth, loans),
               "queue": queue_metrics(cases, truth, loans, review_threshold),
               "loans": len(loans), "lenders": len({l.lender for l in loans})}

    by_id = {l.loan_id: l for l in loans}
    pages = {p.doc_id: {"loan_id": p.loan_id, "lender": p.lender, "doc_type": p.doc_type,
                        "quality": p.quality, "text": p.text}
             for c in cases for lid in c.loan_ids for p in by_id[lid].pages}
    built = datetime.now().isoformat(timespec="seconds")
    data = {
        "build_id": f"{seed}-{n_background}-{built}", "built": built,
        "review_threshold": review_threshold,
        "summary": {"loans": len(loans), "lenders": metrics["lenders"], "cases": len(cases),
                    "review": metrics["queue"]["review_cases"], "monitor": metrics["queue"]["monitor_cases"],
                    "ungrounded_rate": metrics["grounding"]["all"]["ungrounded_rate"]},
        "cases": [{"case_id": c.case_id, "rank": i, "score": c.score,
                   "queue": "review" if c.score >= review_threshold else "monitor", "loan_ids": c.loan_ids, "lenders": c.lenders,
                   "detectors": sorted({f.detector for f in c.findings}),
                   "findings": [{"detector": f.detector, "summary": f.summary, "loan_ids": f.loan_ids} for f in c.findings],
                   "narrative": draft_narrative(c), "cross_lender_only": c.cross_lender_only,
                   "evidence": [fact_json(f) for f in c.evidence]}
                  for i, c in enumerate(cases, 1)],
        "pages": pages,
    }
    (out / "cases.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    (out / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")   # evaluation only, never shipped to the app
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    payload = json.dumps(data, default=str).replace("</", "<\\/")
    (out / "app.html").write_text(TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload), encoding="utf-8")
    return metrics


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fraudlens")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="synthesize portfolio, extract with provenance, detect, rank, build app")
    b.add_argument("--out", type=Path, default=Path("out"))
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--n", type=int, default=1400, help="background loans (rings and look-alikes are added)")
    b.add_argument("--review-threshold", type=float, default=REVIEW_THRESHOLD,
                   help="cases scoring below this go to monitoring instead of the review queue")
    b.add_argument("--model", default="sim",
                   help="sim | oai:<model> (env FRAUDLENS_BASE_URL, FRAUDLENS_API_KEY, FRAUDLENS_MODEL_VERSION)")
    s = sub.add_parser("score", help="score investigator decisions exported from the app")
    s.add_argument("decisions", type=Path)
    s.add_argument("--truth", type=Path, default=Path("out/truth.json"))
    a = ap.parse_args(argv)

    if a.cmd == "build":
        m = build(a.out, a.seed, a.n, a.review_threshold, a.model)
        g, r = m["grounding"], m["ranking"]
        print(f"loans={m['loans']} cases={r['cases']} rings={r['rings']} "
              f"ungrounded={g['all']['ungrounded_rate']:.1%} (scan {g['scan']['ungrounded_rate']:.1%}, "
              f"digital {g['digital']['ungrounded_rate']:.1%})")
        for k in ("@10", "@20", "@30"):
            x = r[k]
            print(f"{k}: precision={x['precision']:.0%} ring_recall={x['ring_recall']:.0%} "
                  f"cross_lender_only={x['tp_cross_lender_only']:.0%} evidence_complete={x['tp_evidence_complete']:.0%}")
        q = m["queue"]
        print(f"queue: review={q['review_cases']} monitor={q['monitor_cases']} (threshold {q['threshold']}) "
              f"workload -{q['workload_reduction']:.0%} ring_recall_in_review={q['ring_recall_review']:.0%} "
              f"fraud_cases_in_monitor={q['fraud_cases_in_monitor']}")
        print(f"app -> {a.out / 'app.html'}")
        return 0
    decisions = json.loads(a.decisions.read_text(encoding="utf-8"))
    decisions = decisions.get("decisions", decisions)
    print(json.dumps(score_decisions(decisions, json.loads(a.truth.read_text(encoding="utf-8"))), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
