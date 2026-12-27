"""Lessons learned: the agent gets better over time.

`python run.py learn` reads failed eval cases (judge reasons + verifier findings), asks the LLM
to distill them into short, general operating rules, and stores them here. The guarded agent
loads these rules into its system prompt on every turn. Lessons are reviewed by a human
(they are plain JSON in data/playbook.json) before being kept.
"""
import json
from .config import DATA

PATH = DATA / "playbook.json"


def load():
    try:
        return json.loads(PATH.read_text()).get("lessons", [])
    except Exception:
        return []


def save(lessons):
    PATH.write_text(json.dumps({"lessons": lessons}, indent=2, ensure_ascii=False))


def as_prompt():
    ls = load()
    if not ls:
        return ""
    return "\n\nLESSONS LEARNED FROM PAST TICKETS (follow these):\n" + "\n".join(f"- {l['rule']}" for l in ls)
