"""Model adapters behind one interface: complete(prompt) -> Completion.
Swapping models = changing a spec string; nothing else in the pipeline knows which vendor it is."""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta

from .util import sha


@dataclass
class Completion:
    text: str
    latency_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float


PROFILES = {
    # name: error rates by failure mode, latency (ms), price per 1k tokens (in, out). Synthetic.
    "incumbent-2025": dict(wrong=0.03, near=0.10, halluc=0.06, para=0.02, fmt=0.010, lat=900, price=(0.003, 0.015)),
    "fast-small":     dict(wrong=0.06, near=0.22, halluc=0.12, para=0.05, fmt=0.030, lat=300, price=(0.0005, 0.002)),
    "frontier-new":   dict(wrong=0.01, near=0.04, halluc=0.02, para=0.01, fmt=0.003, lat=1300, price=(0.005, 0.025)),
    "regressed":      dict(wrong=0.01, near=0.03, halluc=0.22, para=0.01, fmt=0.005, lat=700, price=(0.002, 0.010)),
}


class SimModel:
    """Reads the document correctly, then fails at profile rates. Deterministic per (model, prompt)."""

    def __init__(self, profile: str):
        if profile not in PROFILES:
            raise ValueError(f"unknown sim profile {profile!r}; choose from {sorted(PROFILES)}")
        self.p, self.model_id, self.version = PROFILES[profile], f"sim:{profile}", "1.0"
        self.params = {"temperature": 0}

    def complete(self, prompt: str) -> Completion:
        p = self.p
        r = random.Random(int(sha(self.model_id + prompt)[:16], 16))
        field = re.search(r'extract the field "(.+?)"', prompt).group(1)
        doc = prompt.split("<document>\n", 1)[1].rsplit("\n</document>", 1)[0]
        lines = {m.group(1): m.group(0) for m in re.finditer(r"^(.+?): (.+)$", doc, re.M)}
        line = lines.get(field)
        others = [l for k, l in lines.items() if k != field and "$" in l] or [l for k, l in lines.items() if k != field]
        if line is None:
            if r.random() < p["halluc"]:
                fake = (date(2026, 1, 1) + timedelta(days=r.randint(0, 300))).isoformat() if "Date" in field \
                    else "Not separately stated; see vendor agreement"
                out = {"value": fake, "quote": f"{field}: {fake}" if r.random() < 0.5 else None}
            else:
                out = {"value": None, "quote": None}
        else:
            value = line.split(": ", 1)[1]
            near = "$" in value and any("$" in o for o in others)
            if r.random() < (p["near"] if near else p["wrong"]) and others:
                alt = r.choice(others)
                out = {"value": alt.split(": ", 1)[1], "quote": alt}
            elif r.random() < p["para"]:
                out = {"value": value, "quote": f"The {field.lower()} is {value}"}
            else:
                out = {"value": value, "quote": line}
        text = json.dumps(out)
        if r.random() < p["fmt"]:
            text = "Here is the extracted field: " + text[:-1]
        elif r.random() < 0.3:
            text = "```json\n" + text + "\n```"
        t_in, t_out = len(prompt) // 4, len(text) // 4
        lat = r.lognormvariate(0, 0.35) * p["lat"]
        return Completion(text, lat, t_in, t_out, t_in / 1000 * p["price"][0] + t_out / 1000 * p["price"][1])


class OpenAICompatible:
    """Any /chat/completions endpoint (hosted vendors, gateways, vLLM, Ollama).
    Spec: oai:<model>  with env MSWAP_BASE_URL, MSWAP_API_KEY, optional MSWAP_PRICE_IN/OUT per 1k tokens,
    MSWAP_PARAMS (JSON generation parameters, default {"temperature": 0}) and MSWAP_MODEL_VERSION.
    Leave MSWAP_MODEL_VERSION unset and results are not cached (see Cache)."""

    def __init__(self, model: str):
        self.model_id, self.version = f"oai:{model}", os.environ.get("MSWAP_MODEL_VERSION", "unpinned")
        self.model = model
        self.base = os.environ.get("MSWAP_BASE_URL", "").rstrip("/")
        self.key = os.environ.get("MSWAP_API_KEY", "")
        self.price = (float(os.environ.get("MSWAP_PRICE_IN", 0)), float(os.environ.get("MSWAP_PRICE_OUT", 0)))
        self.params = {"temperature": 0, **json.loads(os.environ.get("MSWAP_PARAMS", "{}"))}
        self.served_model = None
        if not self.base:
            raise ValueError("set MSWAP_BASE_URL for oai: models")

    def complete(self, prompt: str) -> Completion:
        body = json.dumps({"model": self.model, **self.params,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(f"{self.base}/chat/completions", body,
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
        lat = (time.perf_counter() - t0) * 1000
        self.served_model = data.get("model", self.served_model)
        u = data.get("usage", {})
        ti, to = u.get("prompt_tokens", len(prompt) // 4), u.get("completion_tokens", 0)
        return Completion(data["choices"][0]["message"]["content"] or "", lat, ti, to,
                          ti / 1000 * self.price[0] + to / 1000 * self.price[1])


def load_model(spec: str):
    kind, _, name = spec.partition(":")
    if kind == "sim":
        return SimModel(name)
    if kind == "oai":
        return OpenAICompatible(name)
    raise ValueError(f"unknown model spec {spec!r} (use sim:<profile> or oai:<model>)")
