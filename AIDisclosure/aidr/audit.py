"""Append-only, hash-chained audit log with a content-addressed blob store.
Every agent step, rule evaluation and human decision is an event; prompts, outputs and
documents are blobs referenced by SHA-256. Nothing is updated in place."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

GENESIS = "0" * 64


def canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.blobs = self.root / "blobs"
        self.blobs.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "events.jsonl"
        self.path.touch(exist_ok=True)
        evs = self.events()
        self._seq = evs[-1]["seq"] if evs else 0
        self._last = evs[-1]["hash"] if evs else GENESIS

    # ---- blobs ----
    def put_blob(self, text: str) -> str:
        h = sha(text)
        p = self.blobs / f"{h}.txt"
        if not p.exists():
            p.write_text(text, encoding="utf-8", newline="")
        return h

    def get_blob(self, h: str) -> Optional[str]:
        p = self.blobs / f"{h}.txt"
        if not p.exists():
            return None
        with p.open(encoding="utf-8", newline="") as fh:
            text = fh.read()
        return text if sha(text) == h else None

    # ---- events ----
    def append(self, type_: str, actor: str, **payload) -> dict:
        ev = {"seq": self._seq + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
              "type": type_, "actor": actor, "prev_hash": self._last, **payload}
        ev["hash"] = sha(canon(ev))
        with self.path.open("a", encoding="utf-8") as f:
            f.write(canon(ev) + "\n")
        self._seq, self._last = ev["seq"], ev["hash"]
        return ev

    def events(self) -> list[dict]:
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def verify_chain(self) -> dict:
        prev = GENESIS
        for i, ev in enumerate(self.events(), 1):
            body = {k: v for k, v in ev.items() if k != "hash"}
            if ev.get("seq") != i:
                return {"ok": False, "seq": ev.get("seq"), "detail": f"sequence gap at line {i}"}
            if ev.get("prev_hash") != prev:
                return {"ok": False, "seq": i, "detail": "prev_hash does not link to previous event"}
            if sha(canon(body)) != ev.get("hash"):
                return {"ok": False, "seq": i, "detail": "event content does not match its hash (edited)"}
            prev = ev["hash"]
        return {"ok": True, "seq": None, "detail": f"{i if prev != GENESIS else 0} events verified"}
