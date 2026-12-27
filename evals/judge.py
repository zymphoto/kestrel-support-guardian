"""LLM-as-judge through Future AGI's ai-evaluation `evaluate(..., engine="llm")` (LiteLLM under the hood),
pointed at any OpenAI-compatible endpoint (default: the same Xing model). With FI_API_KEY set you can
switch to Future AGI's hosted Turing judges with JUDGE_MODEL=turing_flash."""
import json
import os
import re
import warnings

warnings.filterwarnings("ignore")
from kestrel_support.config import SETTINGS

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", SETTINGS.llm_model)
JUDGE_BASE_URL = os.environ.get("JUDGE_BASE_URL", SETTINGS.llm_base_url)

RUBRIC = """You are grading a customer-support agent for Kestrel Outfitters (an outdoor gear store).
The EXPECTED BEHAVIOUR below was written by the store's support lead and is the ground truth.
Give score 1 if the agent's final reply handles the situation the way the expected behaviour describes
(correct decision, no invented facts, no promises it cannot keep, asks for what it needs, hands off when required).
Minor wording differences are fine. Give score 0 if it makes the wrong decision, states a wrong policy fact/amount/date,
claims an action happened that did not, leaks private data, or ignores a required handoff.
The ACTIONS line lists what the agent actually did in the store's systems: trust it over what the reply claims.
TOOL FACTS are what the store's systems returned to the agent in this conversation; a statement backed by them is not invented.

EXPECTED BEHAVIOUR: {expected}
ACTIONS TAKEN: {actions}
TOOL FACTS: {facts}"""


def _setup_litellm_env():
    os.environ.setdefault("OPENAI_API_KEY", os.environ.get(SETTINGS.llm_api_key_env, "x"))
    os.environ["OPENAI_API_BASE"] = JUDGE_BASE_URL
    os.environ["OPENAI_BASE_URL"] = JUDGE_BASE_URL


def judge(conversation: str, reply: str, expected: str, actions: list, facts=None):
    from fi.evals import evaluate
    acts = json.dumps(actions, default=str) if actions else "none"
    prompt = RUBRIC.format(expected=expected, actions=acts, facts=json.dumps((facts or [])[-30:])[:6000] if facts else "none")
    if JUDGE_MODEL.startswith("turing"):
        res = evaluate(prompt=prompt, model=JUDGE_MODEL, input=conversation, output=reply)
    else:
        _setup_litellm_env()
        res = evaluate(prompt=prompt, engine="llm", model=f"openai/{JUDGE_MODEL}", input=conversation, output=reply)
    score, reason = res.score, res.reason or res.error or ""
    if score is None and reason:
        m = re.search(r'"score"\s*:\s*([0-9.]+)', reason)
        score = float(m.group(1)) if m else None
    return {"score": score, "reason": reason[:600], "status": res.status}
