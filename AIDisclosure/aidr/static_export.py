"""Export a static, serverless build of the reviewer app (for GitHub Pages).

The published audit log, retained blobs, evidence spans and the Python rule-replay result are
embedded in the page. A small in-browser shim (app/static-api.js) answers the same /api/* calls the
local server does; reviewer actions are appended to a hash-chained continuation of the log kept in
the visitor's browser. Truth labels are never exported."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .audit import AuditLog
from .checks import evaluate_doc, split_systems
from .metrics import lenders
from .review import findings_sha, lender_state

APP_DIR = Path(__file__).resolve().parent.parent / "app"
MARKER = '<script>\n"use strict";'


def snapshot(log: AuditLog) -> dict:
    events = log.events()
    blobs, info = {}, {}
    for l in lenders(log):
        st = lender_state(log, l, events)
        doc = log.get_blob(st["doc_sha"])
        crit = log.get_blob(st["start"]["criteria_sha"])
        for h, t in ((st["doc_sha"], doc), (st["start"]["criteria_sha"], crit)):
            if t is not None:
                blobs[h] = t
        outputs, missing = [], []
        for c in st["llm_calls"]:
            p, o = log.get_blob(c["prompt_sha"]), log.get_blob(c["output_sha"])
            if p is not None:
                blobs[c["prompt_sha"]] = p
            if o is not None:
                blobs[c["output_sha"]] = o
            if p is None or o is None:
                missing.append(f"S{c['system_idx']} " + "/".join(n for n, b in (("prompt", p), ("output", o)) if b is None))
            outputs.append(o)
        replay_ok = None
        if doc is not None and crit is not None and not missing:
            replay = evaluate_doc(l, doc, outputs, json.loads(crit), st["mode"]["trust_llm"])
            replay_ok = findings_sha(replay) == st["check"]["findings_sha"]
        offsets = {i: start for i, (_, start, _) in enumerate(split_systems(doc or ""), 1)}
        spans = {}
        for f in st["check"]["findings"]:
            row = []
            for ev in f["evidence"]:
                q = ev.get("quote")
                pos = (doc or "").find(q, offsets.get(f["system_idx"], 0)) if q else -1
                row.append([pos, pos + len(q)] if pos >= 0 else None)
            spans[f["id"]] = row
        first = st["llm_calls"][0] if st["llm_calls"] else {}
        info[l] = {"doc_retained": doc is not None, "criteria_retained": crit is not None,
                   "rules_version": st["start"]["rules_version"], "missing": missing, "calls": len(outputs),
                   "model": f"{first.get('model_id', '?')} v{first.get('model_version', '?')}",
                   "replay_ok": replay_ok, "spans": spans}
    built = datetime.now().isoformat(timespec="seconds")
    return {"build_id": f"{len(events)}-{events[-1]['hash'][:12] if events else 'empty'}", "built": built,
            "chain": log.verify_chain(), "events": events, "blobs": blobs, "lenders": info}


def export(data: Path, out: Path) -> dict:
    snap = snapshot(AuditLog(data / "audit"))
    html = (APP_DIR / "index.html").read_text(encoding="utf-8")
    if html.count(MARKER) != 1:
        raise RuntimeError("app/index.html changed: cannot find the main script to inject the static shim before")
    shim = (APP_DIR / "static-api.js").read_text(encoding="utf-8")
    payload = json.dumps(snap, ensure_ascii=False).replace("</", "<\\/")
    inject = (f'<script id="snapshot" type="application/json">{payload}</script>\n'
              f"<script>\n{shim}\n</script>\n")
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(html.replace(MARKER, inject + MARKER), encoding="utf-8")
    return {"events": len(snap["events"]), "blobs": len(snap["blobs"]), "lenders": len(snap["lenders"]),
            "chain_ok": snap["chain"]["ok"]}
