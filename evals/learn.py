"""Self-improvement loop: turn failed eval cases (TRAIN split only) into general operating rules.

python -m evals.learn [--variant guarded_v1]
Writes data/playbook.json. Review it (it's plain JSON) before running guarded_v2.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kestrel_support import llm, playbook  # noqa: E402

PROMPT = """You maintain the operating playbook for a customer-support AI agent at an outdoor gear store.
Below are conversations where the agent FAILED an evaluation, with the grader's reason and automated check failures.
Write at most 6 short, GENERAL rules (one sentence each) that would prevent this class of failure in future,
without mentioning specific order numbers, customers or amounts. Do not restate rules that are generic
("be accurate"); each rule must be a concrete behaviour. Return JSON: {{"lessons": [{{"rule": "...", "from_cases": ["S03"]}}]}}

FAILED CASES:
{cases}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="guarded_v1")
    a = ap.parse_args()
    raw = ROOT / "results" / "raw" / f"{a.variant}.jsonl"
    recs = [json.loads(l) for l in raw.read_text().splitlines() if l.strip()]
    fails = [r for r in recs if not r["passed"] and r["split"] == "train"]
    if not fails:
        print("No train-split failures to learn from.")
        return
    cases = []
    for r in fails:
        convo = "\n".join(f"CUSTOMER: {t['user']}\nAGENT: {t['reply']}\nTOOLS: {[x['name'] for x in t['tools']]}" for t in r["turns"])
        cases.append(f"[{r['id']}] {convo}\nCHECK FAILURES: {r['check_failures']}\nGRADER: {r['judge']['reason'][:400]}")
    resp = llm.chat([{"role": "user", "content": PROMPT.format(cases="\n\n".join(cases))}], temperature=0.2)
    txt = resp.choices[0].message.content or ""
    m = re.search(r"\{.*\}", txt, re.S)
    lessons = json.loads(m.group(0))["lessons"] if m else []
    playbook.save(lessons)
    print(f"Learned {len(lessons)} lessons from {len(fails)} failed train cases ({[r['id'] for r in fails]}):")
    for l in lessons:
        print(" -", l["rule"], l.get("from_cases"))


if __name__ == "__main__":
    main()
