"""Agent review pipeline, event-sourced state, and decision reconstruction."""
from __future__ import annotations

import copy
import json
from typing import Optional

from .audit import AuditLog, canon, sha
from .checks import build_prompt, evaluate_doc, load_criteria, split_systems

AGENT = "agent:disclosure-reviewer"
RULES = "rules:aidr-checks"
STATUSES = {"PASS", "GAP", "REVIEW", "N/A"}
OUTCOMES = {"SATISFACTORY", "DEFICIENCIES", "REQUEST_INFO"}


def findings_sha(findings: list[dict]) -> str:
    return sha(canon([{k: f[k] for k in ("id", "status")} for f in findings]))


def run_review(log: AuditLog, lender: str, doc: str, extractor, retain: bool = True, trust_llm: bool = False) -> list[dict]:
    crit = load_criteria()
    crit_sha = log.put_blob(canon(crit))
    doc_sha = log.put_blob(doc)
    start = log.append("review_started", AGENT, lender=lender, doc_sha=doc_sha, criteria_sha=crit_sha,
                       rules_version=crit["version"], mode={"retain_llm_records": retain, "trust_llm": trust_llm})
    outputs, calls = [], []
    for idx, (name, _, block) in enumerate(split_systems(doc), 1):
        prompt = build_prompt(block)
        out = extractor.complete(prompt)
        if retain:
            log.put_blob(prompt)
            log.put_blob(out)
        ev = log.append("llm_call", AGENT, lender=lender, system_idx=idx, system=name,
                        model_id=extractor.model_id, model_version=extractor.version, params=extractor.params,
                        prompt_sha=sha(prompt), output_sha=sha(out), retained=retain)
        outputs.append(out)
        calls.append(ev["hash"])
    findings = evaluate_doc(lender, doc, outputs, crit, trust_llm)
    log.append("check_eval", RULES, lender=lender, rules_version=crit["version"], review_seq=start["seq"],
               llm_call_hashes=calls, findings=findings, findings_sha=findings_sha(findings))
    return findings


# ---------- state derived from events ----------
def lender_events(events: list[dict], lender: str) -> list[dict]:
    return [e for e in events if e.get("lender") == lender]


def lender_state(log: AuditLog, lender: str, events: Optional[list[dict]] = None) -> dict:
    evs = lender_events(events if events is not None else log.events(), lender)
    starts = [e for e in evs if e["type"] == "review_started"]
    if not starts:
        return {"lender": lender, "reviewed": False}
    start = starts[-1]
    after = [e for e in evs if e["seq"] >= start["seq"]]
    check = next((e for e in after if e["type"] == "check_eval"), None)
    findings = copy.deepcopy(check["findings"]) if check else []
    by_id = {f["id"]: f for f in findings}
    overrides = []
    for e in after:
        if e["type"] == "human_review" and e["finding_id"] in by_id:
            f = by_id[e["finding_id"]]
            f.setdefault("history", []).append({"from": f["status"], "to": e["to_status"], "reason": e["reason"],
                                                "actor": e["actor"], "ts": e["ts"], "seq": e["seq"]})
            f["status"] = e["to_status"]
            overrides.append(e)
    dets = [e for e in after if e["type"] == "determination"]
    det = dets[-1] if dets else None
    if det and any(o["seq"] > det["seq"] for o in overrides):
        det = {**det, "stale": True}
    return {"lender": lender, "reviewed": True, "start": start, "check": check, "findings": findings,
            "llm_calls": [e for e in after if e["type"] == "llm_call"], "determination": det,
            "doc_sha": start["doc_sha"], "mode": start["mode"]}


def open_items(findings: list[dict]) -> dict:
    return {"REVIEW": sum(f["status"] == "REVIEW" for f in findings),
            "GAP": sum(f["status"] == "GAP" for f in findings)}


def record_review(log: AuditLog, lender: str, finding_id: str, to_status: str, reason: str, actor: str) -> dict:
    st = lender_state(log, lender)
    f = next((x for x in st.get("findings", []) if x["id"] == finding_id), None)
    if f is None:
        raise ValueError("unknown finding")
    if to_status not in STATUSES or to_status == f["status"]:
        raise ValueError("invalid or unchanged status")
    if len(reason.strip()) < 10 or not actor.strip():
        raise ValueError("reviewer name and a reason of at least 10 characters are required")
    return log.append("human_review", f"human:{actor.strip()}", lender=lender, finding_id=finding_id,
                      from_status=f["status"], to_status=to_status, reason=reason.strip())


def record_determination(log: AuditLog, lender: str, outcome: str, note: str, actor: str) -> dict:
    st = lender_state(log, lender)
    if not st.get("reviewed"):
        raise ValueError("lender not reviewed")
    if outcome not in OUTCOMES:
        raise ValueError("invalid outcome")
    if len(note.strip()) < 10 or not actor.strip():
        raise ValueError("reviewer name and a note of at least 10 characters are required")
    o = open_items(st["findings"])
    if outcome != "REQUEST_INFO" and o["REVIEW"]:
        raise ValueError(f"{o['REVIEW']} finding(s) still need review; resolve them or request information")
    if outcome == "SATISFACTORY" and o["GAP"]:
        raise ValueError(f"{o['GAP']} gap(s) open; SATISFACTORY not allowed")
    return log.append("determination", f"human:{actor.strip()}", lender=lender, outcome=outcome, note=note.strip(),
                      review_seq=st["start"]["seq"], final_findings_sha=findings_sha(st["findings"]),
                      open_gaps=o["GAP"])


# ---------- reconstruction ----------
def reconstruct(log: AuditLog, lender: str) -> dict:
    steps = []

    def step(name, ok, detail=""):
        steps.append({"step": name, "ok": bool(ok), "detail": detail})
        return ok

    chain = log.verify_chain()
    step("audit chain intact", chain["ok"], chain["detail"])
    events = log.events()
    st = lender_state(log, lender, events)
    det = st.get("determination") if st.get("reviewed") else None
    if not step("human determination recorded", det is not None and not det.get("stale"),
                "stale: findings changed after determination" if det and det.get("stale") else ""):
        return {"lender": lender, "reconstructable": False, "steps": steps}

    doc = log.get_blob(st["doc_sha"])
    crit = log.get_blob(st["start"]["criteria_sha"])
    step("disclosure document retained", doc is not None, st["doc_sha"][:12])
    step("criteria version retained", crit is not None, st["start"]["rules_version"])
    outputs, missing = [], []
    for c in st["llm_calls"]:
        p, o = log.get_blob(c["prompt_sha"]), log.get_blob(c["output_sha"])
        if p is None or o is None:
            missing.append(f"S{c['system_idx']} " + "/".join(n for n, b in (("prompt", p), ("output", o)) if b is None))
        outputs.append(o)
    step("model prompts and outputs retained", not missing,
         "missing: " + ", ".join(missing) if missing else f"{len(outputs)} calls, model {st['llm_calls'][0]['model_id']} "
         f"v{st['llm_calls'][0]['model_version']}" if outputs else "no calls")
    if doc is None or crit is None or missing:
        return {"lender": lender, "reconstructable": False, "steps": steps}

    replay = evaluate_doc(lender, doc, outputs, json.loads(crit), st["mode"]["trust_llm"])
    step("rule evaluation replays to the recorded findings", findings_sha(replay) == st["check"]["findings_sha"])
    step("human overrides reproduce the determination's findings", findings_sha(st["findings"]) == det["final_findings_sha"],
         f"{sum(len(f.get('history', [])) for f in st['findings'])} override(s)")
    ok = all(s["ok"] for s in steps)
    return {"lender": lender, "reconstructable": ok, "steps": steps, "outcome": det["outcome"], "actor": det["actor"]}
