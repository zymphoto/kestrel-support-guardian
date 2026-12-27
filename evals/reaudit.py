"""Re-run the final-reply grounding audit on stored records with the current verifier
(used after fixing a bug in the audit itself, so every variant is audited by the same code).

python -m evals.reaudit baseline guarded_v1 ...
"""
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kestrel_support.verifier import verify  # noqa: E402

AUDIT_VERSION = 2

for v in sys.argv[1:]:
    p = ROOT / "results" / "raw" / f"{v}.jsonl"
    out = []
    for l in p.read_text().splitlines():
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("audit_version") != AUDIT_VERSION:
            ev = r.get("evidence") or []
            vv = verify(r["final_reply"], ev, [t["user"] for t in r["turns"]], r["state"]["actions"])
            r["hallucination"] = {"flagged": not vv.passed, "unsupported_numbers": vv.unsupported_numbers,
                                  "contradicted": vv.contradicted, "unbacked_actions": vv.unbacked_actions,
                                  "claim_support_ratio": round(vv.supported_ratio, 3)}
            r["audit_version"] = AUDIT_VERSION
        out.append(json.dumps(r, default=str))
    p.write_text("\n".join(out) + "\n")
    print(v, "re-audited", len(out))
