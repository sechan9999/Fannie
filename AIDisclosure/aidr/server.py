"""Local reviewer app: stdlib HTTP server. All writes go through the audit log; state is derived from it."""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import unquote

from .audit import AuditLog
from .checks import split_systems
from .metrics import compute, lenders
from .review import lender_state, open_items, reconstruct, record_determination, record_review

APP = Path(__file__).resolve().parent.parent / "app" / "index.html"


def lender_payload(log: AuditLog, lender: str) -> dict:
    events = log.events()
    st = lender_state(log, lender, events)
    if not st.get("reviewed"):
        return {"lender": lender, "reviewed": False}
    doc = log.get_blob(st["doc_sha"]) or ""
    offsets = {i: start for i, (_, start, _) in enumerate(split_systems(doc), 1)}
    for f in st["findings"]:
        for ev in f["evidence"]:
            q = ev.get("quote")
            pos = doc.find(q, offsets.get(f["system_idx"], 0)) if q else -1
            ev["span"] = [pos, pos + len(q)] if pos >= 0 else None
    return {"lender": lender, "reviewed": True, "doc": doc, "mode": st["mode"], "findings": st["findings"],
            "open": open_items(st["findings"]), "determination": st["determination"],
            "timeline": [e for e in events if e.get("lender") == lender]}


class Handler(BaseHTTPRequestHandler):
    log: AuditLog
    truth: Path

    def _send(self, code: int, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass

    def do_GET(self):
        p = unquote(self.path.split("?")[0])
        try:
            if p in ("/", "/index.html"):
                return self._send(200, APP.read_bytes(), "text/html")
            if p == "/api/lenders":
                ev = self.log.events()
                rows = []
                for l in lenders(self.log):
                    st = lender_state(self.log, l, ev)
                    det = st["determination"]
                    rows.append({"lender": l, "open": open_items(st["findings"]),
                                 "systems": len({f["system_idx"] for f in st["findings"]}),
                                 "retained": st["mode"]["retain_llm_records"],
                                 "determination": det and {"outcome": det["outcome"], "stale": det.get("stale", False)}})
                return self._send(200, rows)
            if m := re.fullmatch(r"/api/lender/(\w+)", p):
                return self._send(200, lender_payload(self.log, m.group(1)))
            if m := re.fullmatch(r"/api/reconstruct/(\w+)", p):
                return self._send(200, reconstruct(self.log, m.group(1)))
            if m := re.fullmatch(r"/api/blob/([0-9a-f]{64})", p):
                text = self.log.get_blob(m.group(1))
                return self._send(200, {"sha": m.group(1), "text": text, "retained": text is not None})
            if p == "/api/metrics":
                return self._send(200, compute(self.log, self.truth))
            return self._send(404, {"error": "not found"})
        except Exception as e:  # surface errors to the UI instead of dropping the connection
            return self._send(500, {"error": str(e)})

    def do_POST(self):
        p = self.path
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if p == "/api/review":
                ev = record_review(self.log, body["lender"], body["finding_id"], body["to_status"],
                                   body.get("reason", ""), body.get("actor", ""))
            elif p == "/api/determination":
                ev = record_determination(self.log, body["lender"], body["outcome"], body.get("note", ""),
                                          body.get("actor", ""))
            else:
                return self._send(404, {"error": "not found"})
            return self._send(200, ev)
        except (ValueError, KeyError) as e:
            return self._send(400, {"error": str(e)})


def serve(data: Path, port: int = 8790) -> None:
    Handler.log = AuditLog(data / "audit")
    Handler.truth = data / "truth.json"
    httpd = HTTPServer(("127.0.0.1", port), Handler)
    print(f"Reviewer app: http://127.0.0.1:{port}  (audit log: {data / 'audit' / 'events.jsonl'})", flush=True)
    httpd.serve_forever()
