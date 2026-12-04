"""python -m mswap golden
python -m mswap eval --incumbent sim:incumbent-2025 --challengers sim:fast-small,sim:frontier-new,sim:regressed"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from .util import pct
from . import golden as G
from .evaluate import POLICY, Cache, gate, mcnemar, run_model, summarize
from .models import load_model

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "app" / "template.html"
DEFAULT_GOLDEN = ROOT / "golden" / "golden_v1.jsonl"


def evaluate(incumbent: str, challengers: list[str], golden_path: Path, out: Path, cache_dir: Path | None) -> dict:
    t0 = time.perf_counter()
    items, gsha = G.load(golden_path)
    cache = Cache(cache_dir) if cache_dir else None
    specs = [incumbent] + challengers
    rows, summ = {}, {}
    for spec in specs:
        m = load_model(spec)
        rows[spec] = run_model(m, items, cache)
        summ[spec] = {**summarize(rows[spec]), "model_id": m.model_id, "version": m.version,
                      "params": getattr(m, "params", {}), "served_model": getattr(m, "served_model", None),
                      "cache_used": bool(cache) and Cache.usable(m)}
        if cache and not Cache.usable(m):
            print(f"warning: {spec} has no pinned version (set MSWAP_MODEL_VERSION); not cached", file=sys.stderr)
    results = {}
    for ch in challengers:
        test = mcnemar(rows[incumbent], rows[ch])
        results[ch] = {**gate(summ[incumbent], summ[ch], test), "mcnemar": test}
    wall = time.perf_counter() - t0
    report = {
        "built": datetime.now().isoformat(timespec="seconds"), "wall_seconds": round(wall, 2),
        "cached_share": sum(summ[x]["cached_share"] for x in specs) / len(specs),
        "golden": {"path": golden_path.name, "sha": gsha, "n": len(items)}, "policy": POLICY,
        "incumbent": incumbent, "challengers": challengers, "summary": summ, "results": results,
        "items": [{k: it[k] for k in ("id", "category", "doc_type", "field", "context", "expected")} for it in items],
        "rows": {s: [{k: r[k] for k in ("id", "value", "quote", "correct", "grounded", "format_ok", "hallucinated",
                                        "latency_ms")} | {"text": r["text"][:400]} for r in rs] for s, rs in rows.items()},
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(report).replace("</", "<\\/"))
    (out / "index.html").write_text(html, encoding="utf-8")
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="mswap")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("golden", help="regenerate the golden set (deterministic)")
    g.add_argument("--out", type=Path, default=DEFAULT_GOLDEN)
    g.add_argument("--per-category", type=int, default=60)
    g.add_argument("--seed", type=int, default=2026)
    e = sub.add_parser("eval", help="evaluate challengers against the incumbent and build the report app")
    e.add_argument("--incumbent", default="sim:incumbent-2025")
    e.add_argument("--challengers", default="sim:fast-small,sim:frontier-new,sim:regressed")
    e.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    e.add_argument("--out", type=Path, default=Path("out"))
    e.add_argument("--cache", default=".cache", help="response cache dir; empty string disables")
    e.add_argument("--fail-on-hold", action="store_true",
                   help="exit 1 if any challenger is HOLD (default: exit 1 only when every challenger is HOLD)")
    a = ap.parse_args(argv)

    if a.cmd == "golden":
        h = G.save(G.generate(a.per_category, a.seed), a.out)
        print(f"golden -> {a.out} sha256={h[:12]}")
        return 0
    r = evaluate(a.incumbent, [c for c in a.challengers.split(",") if c], a.golden, a.out,
                 Path(a.cache) if a.cache.strip() else None)
    inc = r["summary"][a.incumbent]
    print(f"golden {r['golden']['sha'][:12]} n={r['golden']['n']}  decided in {r['wall_seconds']}s")
    print(f"  {a.incumbent:24} acc={pct(inc['accuracy'])} halluc={pct(inc['hallucination_rate'])} (incumbent)")
    for ch, res in r["results"].items():
        s = r["summary"][ch]
        fails = ", ".join(c["check"] for c in res["checks"] if not c["ok"]) or "-"
        print(f"  {ch:24} acc={pct(s['accuracy'])} halluc={pct(s['hallucination_rate'])} "
              f"-> {res['verdict']} (failed: {fails}; McNemar p={res['mcnemar']['p_value']:.3g})")
    print(f"report -> {a.out / 'index.html'}")
    verdicts = [res["verdict"] for res in r["results"].values()]
    held = [v == "HOLD" for v in verdicts]
    if held and (all(held) or (a.fail_on_hold and any(held))):
        print("gate: HOLD -> exit 1", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
