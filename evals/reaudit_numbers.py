"""Audit v3: the business date ("today", stated in both agents' system prompts) counts as evidence.
Only the deterministic numeric check changes, so this recomputes just that part (no NLI rerun).
python -m evals.reaudit_numbers baseline guarded_v1 ..."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kestrel_support.config import SETTINGS  # noqa: E402
from kestrel_support.verifier import _evidence_numbers, _numbers, normalize  # noqa: E402

for v in sys.argv[1:]:
    p = ROOT / "results" / "raw" / f"{v}.jsonl"
    out = []
    for l in p.read_text().splitlines():
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("audit_version", 0) < 3:
            ev = (r.get("evidence") or []) + [f"Today is {SETTINGS.as_of_date}."]
            allowed = _evidence_numbers(ev) | _evidence_numbers([t["user"] for t in r["turns"]])
            h = r["hallucination"]
            h["unsupported_numbers"] = sorted(_numbers(normalize(r["final_reply"])) - allowed, key=float)
            h["flagged"] = bool(h["unsupported_numbers"] or h["contradicted"] or h["unbacked_actions"])
            r["audit_version"] = 3
        out.append(json.dumps(r, default=str))
    p.write_text("\n".join(out) + "\n")
    print(v, "numbers re-audited", len(out))
