"""Future AGI traceAI tracing.

* Always: traceAI's OpenAI instrumentor (`traceai-openai`) records every LLM call as an
  OpenTelemetry span; our agent adds AGENT / TOOL / GUARDRAIL / EVALUATOR / RETRIEVER spans
  using Future AGI's span-kind conventions (`gen_ai.span.kind`).
* With FI_API_KEY + FI_SECRET_KEY set: spans are exported to the Future AGI platform via
  `fi_instrumentation.register(...)` (cloud, or your self-hosted future-agi via FI_BASE_URL).
* Without keys: spans are written locally to traces/spans.jsonl and can be viewed with
  `python run.py trace` or in the web UI.
"""
import json
import os
import threading
from opentelemetry import trace as otel_trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

from .config import SETTINGS, TRACES

_provider = None
_lock = threading.Lock()
SPANS_FILE = TRACES / "spans.jsonl"


class JsonlExporter(SpanExporter):
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def export(self, spans):
        with self._lock, open(self.path, "a") as f:
            for s in spans:
                ctx = s.get_span_context()
                f.write(json.dumps({
                    "name": s.name,
                    "trace_id": format(ctx.trace_id, "032x"),
                    "span_id": format(ctx.span_id, "016x"),
                    "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                    "start": s.start_time, "end": s.end_time,
                    "status": s.status.status_code.name,
                    "attributes": {k: (v if isinstance(v, (str, int, float, bool)) else list(v)) for k, v in (s.attributes or {}).items()},
                }, default=str) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self):
        pass


def setup_tracing():
    global _provider
    with _lock:
        if _provider is not None:
            return _provider
        mode = "local"
        if os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY") and os.environ.get("FI_TRACING", "1") != "0":
            from fi_instrumentation import register
            from fi_instrumentation.fi_types import ProjectType
            _provider = register(project_name=SETTINGS.project_name, project_type=ProjectType.OBSERVE, verbose=False)
            mode = "futureagi"
        else:
            _provider = TracerProvider()
        _provider.add_span_processor(SimpleSpanProcessor(JsonlExporter(SPANS_FILE)))
        try:
            from traceai_openai import OpenAIInstrumentor
            OpenAIInstrumentor().instrument(tracer_provider=_provider)
        except Exception as exc:  # tracing must never break the agent
            print(f"[tracing] traceAI OpenAI instrumentor unavailable: {exc}")
        _provider._kestrel_mode = mode
        return _provider


def tracer():
    return setup_tracing().get_tracer("kestrel-support-guardian")


def mode():
    return getattr(setup_tracing(), "_kestrel_mode", "local")


def shutdown():
    if _provider is not None:
        try:
            _provider.force_flush()
            _provider.shutdown()
        except Exception:
            pass


def set_io(span, inp=None, out=None, kind=None):
    if kind:
        span.set_attribute("gen_ai.span.kind", kind)
        span.set_attribute("fi.span.kind", kind)
    if inp is not None:
        span.set_attribute("input.value", inp if isinstance(inp, str) else json.dumps(inp, default=str)[:8000])
    if out is not None:
        span.set_attribute("output.value", out if isinstance(out, str) else json.dumps(out, default=str)[:8000])


def load_trace(trace_id=None):
    if not SPANS_FILE.exists():
        return []
    spans = [json.loads(l) for l in SPANS_FILE.read_text().splitlines() if l.strip()]
    if trace_id is None and spans:
        roots = [s for s in spans if s["parent_id"] is None and s["name"].startswith("support_turn")]
        trace_id = roots[-1]["trace_id"] if roots else spans[-1]["trace_id"]
    return sorted([s for s in spans if s["trace_id"] == trace_id], key=lambda s: s["start"])


def render_tree(spans):
    by_parent = {}
    for s in spans:
        by_parent.setdefault(s["parent_id"], []).append(s)
    ids = {s["span_id"] for s in spans}
    lines = []

    def walk(s, depth):
        a = s["attributes"]
        kind = a.get("gen_ai.span.kind") or a.get("fi.span.kind") or ""
        ms = (s["end"] - s["start"]) / 1e6
        extra = ""
        for k in ("tool.name", "guard.blocked", "verifier.passed", "verifier.supported_ratio", "gen_ai.usage.output_tokens", "llm.token_count.completion"):
            if k in a:
                extra += f" {k.split('.')[-1]}={a[k]}"
        lines.append(f"{'  ' * depth}- [{kind or 'SPAN'}] {s['name']} ({ms:.0f} ms){extra}")
        for c in by_parent.get(s["span_id"], []):
            walk(c, depth + 1)

    for s in spans:
        if s["parent_id"] is None or s["parent_id"] not in ids:
            walk(s, 0)
    return "\n".join(lines)
