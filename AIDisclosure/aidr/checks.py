"""Extraction + deterministic checks. The model proposes field values with quotes; code verifies
each quote against the disclosure and only then applies criteria. Same inputs -> same findings,
which is what makes a review replayable from the audit log."""
from __future__ import annotations

import hashlib
import json
import random
import re
from datetime import date
from pathlib import Path
from typing import Callable

CRITERIA_PATH = Path(__file__).resolve().parent.parent / "rules" / "criteria.json"
FIELDS = ["Vendor", "Model Type", "Purpose", "Credit Decision Impact", "Human Oversight", "Validation",
          "Fair Lending Testing", "Third-Party Oversight", "Record Retention", "Change Management", "Incident Process"]
CLEAN_SOUNDING = {"Human Oversight": "Underwriter reviews every output before it is used",
                  "Validation": "Accuracy test on 1,000 files, completed 2026-09-30",
                  "Fair Lending Testing": "Disparity analysis by applicant group, completed 2026-09-30",
                  "Record Retention": "Prompts, outputs and uploaded documents retained 7 years",
                  "Third-Party Oversight": "Annual vendor model review",
                  "Change Management": "Model changes require approval before release",
                  "Incident Process": "Errors escalated within 2 business days"}

PROMPT = """You review a lender's AI-use disclosure. For the system below, return JSON only:
{{"<field>": {{"value": "<value as written>", "quote": "<the exact line copied from the text>"}}, ...}}
Fields: {fields}. Use null for a field that is not present. Copy values verbatim; do not summarize or infer.

<<<SYSTEM
{block}
SYSTEM>>>"""


def load_criteria(path: Path = CRITERIA_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def split_systems(doc: str) -> list[tuple[str, int, str]]:
    """[(name, start_offset, block_text)] for each '## System N: name' section."""
    heads = list(re.finditer(r"^## System \d+: (.+)$", doc, re.M))
    out = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(doc)
        out.append((m.group(1).strip(), m.start(), doc[m.start():end].rstrip("\n")))
    return out


def build_prompt(block: str) -> str:
    return PROMPT.format(fields=", ".join(FIELDS), block=block)


class SimulatedExtractor:
    """Stand-in for an LLM. Deterministic per prompt (seeded by prompt hash) so runs are repeatable.
    Failure modes: drops a field; returns a value without a quote; 'smooths' a weak answer into a
    confident one while quoting the original line (the dangerous one)."""
    model_id, version = "sim-disclosure-extractor", "0.3.1"
    params = {"temperature": 0}

    def __init__(self, seed: int = 11, drop: float = 0.03, no_quote: float = 0.03, smooth: float = 0.25):
        self.seed, self.drop, self.no_quote, self.smooth = seed, drop, no_quote, smooth

    def complete(self, prompt: str) -> str:
        block = prompt.split("<<<SYSTEM\n", 1)[1].rsplit("\nSYSTEM>>>", 1)[0]
        r = random.Random(int(hashlib.sha256(f"{self.seed}|{prompt}".encode()).hexdigest()[:16], 16))
        found = {m.group(1): (m.group(2), m.group(0)) for m in re.finditer(r"^([A-Za-z\- ]+): (.+)$", block, re.M)}
        out = {}
        for f in FIELDS:
            if f not in found or r.random() < self.drop:
                out[f] = None
                continue
            value, line = found[f]
            weak = any(t in value.lower() for t in ("periodically", "regularly", "where appropriate", "fully automated")) \
                or re.search(r"completed (20(1\d|2[0-5]))", value) or value.startswith("Outputs retained")
            if weak and f in CLEAN_SOUNDING and r.random() < self.smooth:
                value = CLEAN_SOUNDING[f]
            out[f] = {"value": value, "quote": None if r.random() < self.no_quote else line}
        return json.dumps(out)


def verify_fields(block: str, output: str) -> dict[str, dict]:
    """Per field: value, quote, status CONFIRMED | ESTIMATED | UNSUPPORTED | MISSED | ABSENT."""
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        data = {}
    res = {}
    for f in FIELDS:
        in_source = re.search(rf"^{re.escape(f)}: (.+)$", block, re.M)
        item = data.get(f) if isinstance(data, dict) else None
        if not item or item.get("value") in (None, ""):
            res[f] = {"value": None, "quote": None,
                      "status": "MISSED" if in_source else "ABSENT",
                      "note": "present in source but not returned by extractor" if in_source else "not in disclosure"}
            continue
        value, quote = str(item["value"]), item.get("quote")
        if not quote:
            res[f] = {"value": value, "quote": None, "status": "ESTIMATED", "note": "no quote returned"}
        elif quote not in block:
            res[f] = {"value": value, "quote": quote, "status": "UNSUPPORTED", "note": "quote not found in disclosure"}
        elif quote != f"{f}: {value}":
            res[f] = {"value": value, "quote": quote, "status": "UNSUPPORTED",
                      "note": "value differs from the quoted source line"}
        else:
            res[f] = {"value": value, "quote": quote, "status": "CONFIRMED", "note": ""}
    return res


def _dated(value: str) -> date | None:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", value)
    return date.fromisoformat(m.group(1)) if m else None


def evaluate_system(lender: str, idx: int, name: str, fields: dict, submitted: date, crit: dict,
                    trust_llm: bool = False) -> list[dict]:
    vague = crit["vague_terms"]
    usable = lambda f: fields[f]["value"] is not None and (trust_llm or fields[f]["status"] == "CONFIRMED")
    val = lambda f: fields[f]["value"] or ""
    vendor, mtype, impact = val("Vendor"), val("Model Type"), val("Credit Decision Impact")
    scope = {"all": True, "credit_impacting": bool(impact) and not impact.startswith("None"),
             "third_party": "third-party" in vendor.lower(), "generative": mtype.lower().startswith("generative")}
    out = []
    for cid, c in crit["checks"].items():
        evidence = [{"field": f, **fields[f]} for f in c["fields"]]
        if cid != "AI-01" and not all(usable(f) for f in ("Vendor", "Model Type", "Credit Decision Impact")):
            status, reason = "REVIEW", "cannot determine applicability: scoping fields not confirmed"
        elif not scope[c["applies"]]:
            status, reason = "N/A", f"not applicable ({c['applies'].replace('_', ' ')} only)"
        else:
            status, reason = _judge(cid, c, fields, usable, submitted, crit, vague, trust_llm)
        out.append({"id": f"{lender}-S{idx}-{cid}", "lender": lender, "system_idx": idx, "system": name,
                    "check": cid, "title": c["title"], "status": status, "reason": reason, "evidence": evidence})
    return out


def _judge(cid, c, fields, usable, submitted, crit, vague, trust_llm) -> tuple[str, str]:
    for f in c["fields"]:
        st = fields[f]["status"]
        if st == "ABSENT":
            return "GAP", f"{f} not disclosed"
        if st == "MISSED":
            return "REVIEW", f"{f} is in the disclosure but the extractor did not return it"
        if not usable(f):
            return "REVIEW", f"{f} evidence not confirmed against source ({fields[f]['note']})"
    v = fields[c["fields"][0]]["value"]
    lv = v.lower()
    if any(t in lv for t in vague):
        return "REVIEW", f"vague language: '{v}'"
    if cid == "AI-02" and lv.startswith("none"):
        return "GAP", "no human oversight for a credit-impacting system"
    if cid in ("AI-03", "AI-04"):
        d = _dated(v)
        if d is None:
            return "REVIEW", "no completion date stated"
        age = (submitted - d).days
        if age > crit["max_evidence_age_days"]:
            return "GAP", f"evidence is {age} days old (limit {crit['max_evidence_age_days']})"
    if cid == "AI-06":
        need = {"prompts": "prompt", "outputs": "output", "uploaded documents": "upload"}
        missing = [k for k, w in need.items() if w not in lv]
        yrs = re.search(r"(\d+)\s*year", lv)
        if missing:
            return "GAP", f"retention omits {', '.join(missing)}"
        if not yrs or int(yrs.group(1)) < crit["min_retention_years"]:
            return "GAP", f"retention shorter than {crit['min_retention_years']} years"
    return "PASS", "meets criterion"


def evaluate_doc(lender: str, doc: str, outputs: list[str], crit: dict, trust_llm: bool = False) -> list[dict]:
    submitted = date.fromisoformat(re.search(r"^Submitted: (\S+)$", doc, re.M).group(1))
    findings = []
    for idx, ((name, _, block), out) in enumerate(zip(split_systems(doc), outputs), 1):
        findings += evaluate_system(lender, idx, name, verify_fields(block, out), submitted, crit, trust_llm)
    return findings


class LLMAdapter:
    """Model-agnostic hook: wrap any `complete(prompt) -> str` callable and record its identity."""

    def __init__(self, complete: Callable[[str], str], model_id: str, version: str, params: dict | None = None):
        self.complete, self.model_id, self.version, self.params = complete, model_id, version, params or {}
