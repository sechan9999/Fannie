"""Fast evaluator: score every golden item, compare challenger vs incumbent, apply the swap gate."""
from __future__ import annotations

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .llmjson import parse_json_reply
from .util import canon, pct, sha

POLICY = {
    "max_category_drop": 0.02,      # no category may fall more than 2 points below the incumbent
    "max_hallucination_rate": None,  # None = must not exceed the incumbent's
    "min_grounding_rate": 0.98,     # answered values must quote a verbatim line containing the value
    "min_format_validity": 0.99,
}


def parse(text: str):
    """Same reply parser the production extractors use (mswap/llmjson.py), so the format gate
    measures what the pipeline would actually accept."""
    d = parse_json_reply(text)
    return d if isinstance(d, dict) and "value" in d else None


def score_item(item: dict, text: str) -> dict:
    d = parse(text)
    if d is None:
        return {"format_ok": False, "correct": False, "grounded": False, "hallucinated": False, "value": None, "quote": None}
    value = None if d.get("value") in (None, "") else str(d["value"]).strip()
    quote = d.get("quote")
    exp = item["expected"]
    correct = value is None if exp is None else value == exp
    grounded = value is None or (isinstance(quote, str) and quote in item["context"].splitlines() and value in quote)
    return {"format_ok": True, "correct": correct, "grounded": grounded,
            "hallucinated": exp is None and value is not None, "value": value, "quote": quote}


def cache_key(model, prompt: str) -> str:
    """Prompt plus every generation parameter: changing temperature or max_tokens is a new result."""
    return sha(prompt + "\x00" + canon(getattr(model, "params", {}) or {}))


class Cache:
    """Results keyed by (model, version, prompt + params hash): re-running an evaluation costs nothing.
    An unpinned model version is never cached: the vendor can change the model under the same name,
    and a stale hit would silently report the old model's results."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def usable(model) -> bool:
        return model.version not in ("", "unpinned", "latest", None)

    def _path(self, model) -> Path:
        params = sha(canon(getattr(model, "params", {}) or {}))[:8]
        return self.root / (re.sub(r"[^\w.-]", "_", f"{model.model_id}@{model.version}-p{params}") + ".jsonl")

    def load(self, model) -> dict:
        if not self.usable(model):
            return {}
        p = self._path(model)
        if not p.exists():
            return {}
        return {r["prompt_sha"]: r for r in map(json.loads, p.read_text(encoding="utf-8").splitlines()) if r}

    def add(self, model, rows: list[dict]) -> None:
        if not self.usable(model):
            return
        with self._path(model).open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")


def run_model(model, items: list[dict], cache: Cache | None = None, workers: int = 8) -> list[dict]:
    cached = cache.load(model) if cache else {}
    key = {it["id"]: cache_key(model, it["prompt"]) for it in items}
    todo = [it for it in items if key[it["id"]] not in cached]

    def call(it):
        try:
            c = model.complete(it["prompt"])
            return {"prompt_sha": key[it["id"]], "text": c.text, "latency_ms": c.latency_ms,
                    "tokens_in": c.tokens_in, "tokens_out": c.tokens_out, "cost_usd": c.cost_usd, "error": None}
        except Exception as e:  # a failed call is scored as a format failure, not dropped
            return {"prompt_sha": key[it["id"]], "text": "", "latency_ms": 0, "tokens_in": 0, "tokens_out": 0,
                    "cost_usd": 0, "error": str(e)[:200]}

    with ThreadPoolExecutor(workers) as ex:
        fresh = list(ex.map(call, todo))
    if cache and fresh:
        cache.add(model, [r for r in fresh if not r["error"]])
    by_sha = {**cached, **{r["prompt_sha"]: r for r in fresh}}
    out = []
    for it in items:
        raw = by_sha[key[it["id"]]]
        out.append({"id": it["id"], "category": it["category"], **raw, **score_item(it, raw["text"]),
                    "cached": key[it["id"]] in cached})
    return out


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return (0.0, 0.0)
    p, den = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / den, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def pctl(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    answered = [r for r in rows if r["value"] is not None]
    absent = [r for r in rows if r["category"] == "abstention"]
    cats = {}
    for c in sorted({r["category"] for r in rows}):
        rs = [r for r in rows if r["category"] == c]
        k = sum(r["correct"] for r in rs)
        cats[c] = {"n": len(rs), "accuracy": k / len(rs), "ci95": wilson(k, len(rs))}
    return {"n": n, "accuracy": sum(r["correct"] for r in rows) / n, "categories": cats,
            "hallucination_rate": sum(r["hallucinated"] for r in absent) / max(1, len(absent)),
            "grounding_rate": sum(r["grounded"] for r in answered) / max(1, len(answered)),
            "format_validity": sum(r["format_ok"] for r in rows) / n,
            "errors": sum(bool(r.get("error")) for r in rows),
            "latency_p50_ms": pctl([r["latency_ms"] for r in rows], 0.5),
            "latency_p95_ms": pctl([r["latency_ms"] for r in rows], 0.95),
            "cost_usd": sum(r["cost_usd"] for r in rows),
            "cached_share": sum(r["cached"] for r in rows) / n}


def mcnemar(inc: list[dict], ch: list[dict]) -> dict:
    b = sum(a["correct"] and not c["correct"] for a, c in zip(inc, ch))
    c_ = sum(c["correct"] and not a["correct"] for a, c in zip(inc, ch))
    n, k = b + c_, min(b, c_)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    return {"incumbent_only_right": b, "challenger_only_right": c_, "p_value": p}


def gate(inc_s: dict, ch_s: dict, test: dict, policy: dict = POLICY) -> dict:
    checks = []
    for cat, s in inc_s["categories"].items():
        d = ch_s["categories"][cat]["accuracy"] - s["accuracy"]
        checks.append({"check": f"category:{cat}", "ok": d >= -policy["max_category_drop"],
                       "detail": f"{pct(ch_s['categories'][cat]['accuracy'])} vs {pct(s['accuracy'])} ({pct(d, sign=True)})"})
    lim = policy["max_hallucination_rate"] if policy["max_hallucination_rate"] is not None else inc_s["hallucination_rate"]
    checks.append({"check": "hallucination", "ok": ch_s["hallucination_rate"] <= lim,
                   "detail": f"{pct(ch_s['hallucination_rate'])} (limit {pct(lim)})"})
    checks.append({"check": "grounding", "ok": ch_s["grounding_rate"] >= policy["min_grounding_rate"],
                   "detail": f"{pct(ch_s['grounding_rate'])} (min {pct(policy['min_grounding_rate'], 0)})"})
    checks.append({"check": "format", "ok": ch_s["format_validity"] >= policy["min_format_validity"],
                   "detail": f"{pct(ch_s['format_validity'])} (min {pct(policy['min_format_validity'], 0)})"})
    better = ch_s["accuracy"] >= inc_s["accuracy"]
    checks.append({"check": "overall accuracy not lower", "ok": better,
                   "detail": f"{pct(ch_s['accuracy'])} vs {pct(inc_s['accuracy'])}, McNemar p={test['p_value']:.3g}"})
    ok = all(c["ok"] for c in checks)
    return {"verdict": "SWAP" if ok else "HOLD", "checks": checks,
            "significant": test["p_value"] < 0.05}
