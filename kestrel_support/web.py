"""Tiny web demo (stdlib only): chat on the left, live trace / guard / verifier / approval queue on the right.
A human supervisor approves or denies refunds above the agent limit from the same page."""
import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import tracing
from .agent import SupportAgent

SESSIONS = {}
_LOCK = threading.Lock()
HTML = (Path(__file__).parent / "static" / "index.html").read_text()


def _session(sid, mode):
    with _LOCK:
        key = (sid, mode)
        if key not in SESSIONS:
            SESSIONS[key] = SupportAgent(mode)
        return SESSIONS[key]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            b = HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path.startswith("/api/trace/"):
            tid = self.path.rsplit("/", 1)[-1]
            spans = tracing.load_trace(tid)
            self._json({"tree": tracing.render_tree(spans), "spans": spans})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(n) or b"{}")
        sid = data.get("session") or str(uuid.uuid4())
        mode = data.get("mode", "guarded")
        agent = _session(sid, mode)
        if self.path == "/api/chat":
            try:
                r = agent.respond(data.get("message", ""))
            except Exception as exc:
                return self._json({"error": str(exc)}, 500)
            spans = tracing.load_trace(r.trace_id)
            self._json({"session": sid, "reply": r.reply, "tools": r.tool_calls, "guard": r.guard,
                        "verdicts": r.verdicts, "repaired": r.repaired, "fallback": r.fallback, "blocked": r.blocked,
                        "latency_s": r.latency_s, "trace_id": r.trace_id, "trace_tree": tracing.render_tree(spans),
                        "state": agent.store.snapshot()})
        elif self.path == "/api/approve":
            st = agent.store
            apr = next((a for a in st.approvals if a["approval_id"] == data.get("approval_id")), None)
            if not apr:
                return self._json({"error": "unknown approval"}, 404)
            st.approvals.remove(apr)
            if data.get("decision") == "approve":
                rec = {**apr, "refund_id": st.new_id("RF"), "approved_by": "human supervisor"}
                st.refunds.append(rec)
                st.log("refund_processed", **rec)
            else:
                st.log("refund_denied_by_human", **apr)
            self._json({"session": sid, "state": st.snapshot()})
        elif self.path == "/api/reset":
            with _LOCK:
                SESSIONS.pop((sid, mode), None)
            self._json({"session": sid, "ok": True})
        else:
            self._json({"error": "not found"}, 404)


def serve():
    port = int(os.environ.get("PORT", "8000"))
    tracing.setup_tracing()
    print(f"Kestrel Support Guardian running on http://localhost:{port}  (tracing: {tracing.mode()})")
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
