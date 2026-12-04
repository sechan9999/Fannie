"""Parsing and grounding helpers for live-model replies. The same file is copied into each app
(sgfl, fraudlens, aidr, mswap) so every package stays installable on its own;
tests/test_shared_helpers.py at the repo root fails if the copies drift apart."""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Optional

_FENCE = re.compile(r"```(?:json|JSON)?\s*(.*?)\s*```", re.S)
_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                            "–": "-", "—": "-", " ": " ", "−": "-"})


def parse_json_reply(text: Optional[str]) -> Any:
    """Return the JSON value in a model reply, or None.
    Accepts bare JSON, a ```json fenced block (anywhere in the reply), or prose around one object."""
    if not text:
        return None
    t = text.strip()
    candidates = [t]
    m = _FENCE.search(t)
    if m:
        candidates.insert(0, m.group(1))
    i, j = t.find("{"), t.rfind("}")
    if 0 <= i < j:
        candidates.append(t[i:j + 1])
    for c in candidates:
        try:
            return json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
    return None


def norm(s: str) -> str:
    """Comparison form: Unicode NFKC, typographic quotes/dashes folded, whitespace collapsed, casefolded."""
    s = unicodedata.normalize("NFKC", s).translate(_TRANSLATE)
    return re.sub(r"\s+", " ", s).strip().casefold()


def _loose(quote: str) -> Optional[re.Pattern]:
    q = unicodedata.normalize("NFKC", quote).translate(_TRANSLATE).strip()
    toks = q.split()
    if not toks:
        return None
    return re.compile(r"\s+".join(re.escape(t) for t in toks), re.I)


def find_quote(text: str, quote: Optional[str], start: int = 0, end: Optional[int] = None) -> list[tuple[int, int]]:
    """All spans of `quote` inside text[start:end]. Exact matches first; if none, a match that ignores
    whitespace runs, case and typographic punctuation. Spans index the original text, so
    text[s:e] is what the document really says, not what the model typed."""
    if not quote or not quote.strip():
        return []
    end = len(text) if end is None else end
    spans, pos = [], text.find(quote, start, end)
    while pos >= 0:
        spans.append((pos, pos + len(quote)))
        pos = text.find(quote, pos + 1, end)
    if spans:
        return spans
    pat = _loose(quote)
    if pat is None:
        return []
    folded = unicodedata.normalize("NFKC", text).translate(_TRANSLATE)
    if len(folded) != len(text):      # NFKC changed lengths: spans would not map back safely
        return []
    return [(m.start(), m.end()) for m in pat.finditer(folded, start, end)]


def chat_complete(base_url: str, api_key: str, model: str, prompt: str,
                  params: Optional[dict] = None, timeout: int = 120) -> dict:
    """One call to any OpenAI-compatible /chat/completions endpoint. Returns the parsed response body."""
    import urllib.request
    body = json.dumps({"model": model, **(params or {}),
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", body,
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


class OpenAICompatibleClient:
    """`complete(prompt) -> str` for any OpenAI-compatible endpoint, configured from env:
    <PREFIX>_BASE_URL, <PREFIX>_API_KEY, optional <PREFIX>_MODEL_VERSION (pin it for audit logs)."""

    def __init__(self, model: str, env_prefix: str = "LLM", params: Optional[dict] = None):
        import os
        self.base = os.environ.get(f"{env_prefix}_BASE_URL", "")
        self.key = os.environ.get(f"{env_prefix}_API_KEY", "")
        if not self.base:
            raise ValueError(f"set {env_prefix}_BASE_URL (and {env_prefix}_API_KEY) to use oai:{model}")
        self.model, self.params = model, {"temperature": 0, **(params or {})}
        self.model_id, self.version = f"oai:{model}", os.environ.get(f"{env_prefix}_MODEL_VERSION", "unpinned")
        self.served_model: Optional[str] = None

    def complete(self, prompt: str) -> str:
        data = chat_complete(self.base, self.key, self.model, prompt, self.params)
        self.served_model = data.get("model", self.served_model)
        return data["choices"][0]["message"]["content"] or ""
