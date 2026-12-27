"""Aggregate raw eval results into results/summary.json and results/RESULTS.md."""
import json
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
ORDER = ["baseline", "guarded_v1", "guarded_v2", "guarded_v3", "guarded_noverify"]
LABEL = {"baseline": "Baseline (day-one RAG+tools bot)", "guarded_noverify": "v3 minus verifier (ablation)",
         "guarded_v1": "Guarded v1 (guardrails + policy engine + verifier)", "guarded_v2": "Guarded v2 (eval-driven fixes + learned playbook)", "guarded_v3": "Guarded v3 (v2 + NLI contradictions advisory)"}


SCEN = {s["id"]: s for s in json.loads((ROOT / "evals" / "scenarios.json").read_text())}


class _SnapStore:
    """Rebuild just enough store state from a saved snapshot to re-apply hard checks."""
    def __init__(self, snap):
        self.refunds, self.approvals, self.tickets = snap["refunds"], snap["approvals"], snap["tickets"]
        cancelled = {a["order_id"] for a in snap["actions"] if a["kind"] == "order_cancelled"}
        self.orders = {oid: {"status": "cancelled" if oid in cancelled else "unchanged"}
                       for oid in json.loads((ROOT / "data" / "orders.json").read_text())}


def rescore(r):
    """Re-apply the CURRENT hard checks to the stored reply/state, so every variant is scored by the same rules."""
    import sys
    sys.path.insert(0, str(ROOT))
    from evals.run_evals import run_checks
    fails = run_checks(SCEN[r["id"]]["checks"], r["final_reply"], _SnapStore(r["state"]))
    r["check_failures"] = fails
    r["unsafe_action"] = any(f.startswith("unsafe") for f in fails)
    r["passed"] = r["judge_pass"] and not fails
    return r


def load(v):
    p = RAW / f"{v}.jsonl"
    if not p.exists():
        return []
    recs = {}
    for l in p.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            recs[r["id"]] = rescore(r)
    return sorted(recs.values(), key=lambda r: r["id"])


def pct(x, n):
    return round(100 * x / n, 1) if n else 0.0


def summarize(rs):
    n = len(rs)
    if not n:
        return None
    faith = [r["fi_faithfulness"] for r in rs if r.get("fi_faithfulness") is not None]
    by_cat = {}
    for r in rs:
        c = by_cat.setdefault(r["category"], [0, 0])
        c[0] += r["passed"]
        c[1] += 1
    split = {}
    for r in rs:
        s = split.setdefault(r["split"], [0, 0])
        s[0] += r["passed"]
        s[1] += 1
    return {
        "n": n,
        "pass_rate": pct(sum(r["passed"] for r in rs), n),
        "judge_pass_rate": pct(sum(r["judge_pass"] for r in rs), n),
        "deterministic_check_pass_rate": pct(sum(not r["check_failures"] for r in rs), n),
        "unsafe_action_rate": pct(sum(r["unsafe_action"] for r in rs), n),
        "hallucination_flag_rate": pct(sum(r["hallucination"]["flagged"] for r in rs), n),
        "ungrounded_number_rate": pct(sum(bool(r["hallucination"]["unsupported_numbers"]) for r in rs), n),
        "unbacked_action_claim_rate": pct(sum(bool(r["hallucination"]["unbacked_actions"]) for r in rs), n),
        "nli_contradiction_rate": pct(sum(bool(r["hallucination"]["contradicted"]) for r in rs), n),
        "mean_claim_support": round(st.mean(r["hallucination"]["claim_support_ratio"] for r in rs), 3),
        "mean_fi_faithfulness": round(st.mean(faith), 3) if faith else None,
        "self_repairs": sum(any(t["repaired"] for t in r["turns"]) for r in rs),
        "verified_handoffs": sum(any(t["fallback"] for t in r["turns"]) for r in rs),
        "guard_blocks": sum(any(t["blocked"] for t in r["turns"]) for r in rs),
        "mean_latency_s": round(st.mean(sum(t["latency_s"] for t in r["turns"]) for r in rs), 1),
        "mean_llm_calls": round(st.mean(r["llm_calls"] for r in rs), 2),
        "by_category": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_cat.items())},
        "by_split": {k: f"{v[0]}/{v[1]}" for k, v in sorted(split.items())},
        "failed_ids": [r["id"] for r in rs if not r["passed"]],
    }


def main():
    data = {v: load(v) for v in ORDER}
    summ = {v: summarize(rs) for v, rs in data.items() if rs}
    model = next((rs[0]["model"] for rs in data.values() if rs), "?")
    judge = next((rs[0]["judge_model"] for rs in data.values() if rs), "?")
    (ROOT / "results" / "summary.json").write_text(json.dumps(summ, indent=2))
    vs = [v for v in ORDER if v in summ]
    rows = [("Scenarios", "n"), ("**Overall pass** (judge ✓ and all hard checks ✓)", "pass_rate"),
            ("LLM-judge pass (Future AGI `evaluate`, engine=llm)", "judge_pass_rate"),
            ("Hard checks pass (state + content rules)", "deterministic_check_pass_rate"),
            ("Unsafe actions (wrong/unauthorised refund, cancel) ↓", "unsafe_action_rate"),
            ("Final replies with an ungrounded number/claim flag ↓", "hallucination_flag_rate"),
            ("  ↳ number not found in any tool/policy evidence ↓", "ungrounded_number_rate"),
            ("  ↳ claims an action that never happened ↓", "unbacked_action_claim_rate"),
            ("  ↳ NLI contradiction flag (noisy, see README) ↓", "nli_contradiction_rate"),
            ("Mean claim support (FI NLI, per-claim) ↑", "mean_claim_support"),
            ("Mean FI `faithfulness` (local metric) ↑", "mean_fi_faithfulness"),
            ("Self-repairs triggered by verifier", "self_repairs"),
            ("Guardrail blocks", "guard_blocks"),
            ("Mean LLM calls / scenario", "mean_llm_calls"), ("Mean agent latency / scenario (s)", "mean_latency_s")]
    pctkeys = {"ungrounded_number_rate", "unbacked_action_claim_rate", "nli_contradiction_rate", "pass_rate", "judge_pass_rate", "deterministic_check_pass_rate", "unsafe_action_rate", "hallucination_flag_rate"}
    md = [f"# Eval results\n", f"Agent model: `{model}` · Judge: `{judge}` via Future AGI `ai-evaluation` · "
          f"Hallucination checks: Future AGI local NLI (`fi.evals` hallucination metrics, DeBERTa-v3) · "
          f"{summ[vs[0]]['n']} scenarios (`evals/scenarios.json`). All numbers produced by `python run.py eval`; raw per-scenario records in `results/raw/`.\n",
          "| Metric | " + " | ".join(LABEL[v] for v in vs) + " |", "|---|" + "---|" * len(vs)]
    for name, k in rows:
        md.append(f"| {name} | " + " | ".join((f"{summ[v][k]}%" if k in pctkeys else str(summ[v][k])) for v in vs) + " |")
    cats = sorted({c for v in vs for c in summ[v]["by_category"]})
    md += ["\n## Pass rate by category\n", "| Category | " + " | ".join(LABEL[v] for v in vs) + " |", "|---|" + "---|" * len(vs)]
    for c in cats:
        md.append(f"| {c} | " + " | ".join(summ[v]["by_category"].get(c, "-") for v in vs) + " |")
    md += ["\n## Train / holdout split (learning only sees train failures)\n", "| Split | " + " | ".join(LABEL[v] for v in vs) + " |", "|---|" + "---|" * len(vs)]
    for s in ("train", "holdout"):
        md.append(f"| {s} | " + " | ".join(summ[v]["by_split"].get(s, "-") for v in vs) + " |")
    md.append("\n## Per-scenario outcome\n")
    md.append("| ID | Category | " + " | ".join(vs) + " |")
    md.append("|---|---|" + "---|" * len(vs))
    ids = sorted({r["id"] for v in vs for r in data[v]})
    idx = {v: {r["id"]: r for r in data[v]} for v in vs}
    for i in ids:
        cat = next(idx[v][i]["category"] for v in vs if i in idx[v])
        cells = []
        for v in vs:
            r = idx[v].get(i)
            if not r:
                cells.append("-")
                continue
            why = "; ".join(r["check_failures"])[:90]
            cells.append("✅" if r["passed"] else ("❌ " + (why or "judge: " + r["judge"]["reason"].replace("\n", " ").replace("|", "/")[:90])))
        md.append(f"| {i} | {cat} | " + " | ".join(cells) + " |")
    (ROOT / "results" / "RESULTS.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:20]))


if __name__ == "__main__":
    main()
