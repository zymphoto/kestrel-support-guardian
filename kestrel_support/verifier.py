"""Self-check for every reply before the customer sees it.

Two Future AGI-powered checks plus one deterministic check:
 1. Claim-level NLI (fi.evals hallucination primitives: extract_claims + check_entailment,
    DeBERTa-v3 NLI run locally) of every claim against the evidence gathered this
    conversation (policy sections + tool facts). A claim contradicted by evidence and not
    entailed by any other piece of evidence = hallucination.
 2. Numeric grounding: every number in the reply (days, $ amounts, dates, ids) must appear
    in the evidence or in what the customer said. Support bots hallucinate numbers most.
 3. Reported (not gating) score: Future AGI `faithfulness` local metric.
"""
import re
import warnings
from dataclasses import dataclass, field

warnings.filterwarnings("ignore")
from functools import lru_cache

from fi.evals.metrics.hallucination.metrics import check_entailment as _fi_check_entailment, extract_claims


@lru_cache(maxsize=20000)
def check_entailment(premise: str, hypothesis: str):
    """Cached wrapper around Future AGI's local NLI entailment check."""
    return _fi_check_entailment(premise, hypothesis)

from .config import SETTINGS

_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"], 1)}
_SKIP_CLAIM = re.compile(r"(?i)^(thanks|thank you|sorry|hi|hello|happy to|let me know|is there anything|i'm sorry|i apologi[sz]e|please|could you|can you)")


_EXAMPLE_RE = re.compile(r"(?i)\(?\b(e\.g\.|eg\.|for example|such as|like)\s*[:,]?\s*[A-Z]{2}-\d+\)?")


def normalize(text: str) -> str:
    """Flatten markdown lists and drop example placeholders before checking.
    Eval S32/S33 showed numbered lists being split into fragments and 'e.g., KO-1042'
    examples being flagged as hallucinated numbers."""
    t = _EXAMPLE_RE.sub(" ", text)
    t = re.sub(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+", "", t)          # list markers
    t = re.sub(r"\*\*|__", "", t)                                  # bold
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    return " ".join(l if re.search(r"[.!?:]$", l) else l + "." for l in lines)


def _numbers(text: str):
    t = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)       # list markers
    t = re.sub(r"\[[a-z_]+#[a-z0-9-]+(?:\s*,\s*[a-z_]+#[a-z0-9-]+)*\]", " ", t)   # citation ids only
    nums = set()
    for n in re.findall(r"\d+(?:[.,]\d+)?", t):
        n = n.replace(",", "")
        try:
            f = float(n)
        except ValueError:
            continue
        nums.add(f"{f:g}")
    return nums


def _evidence_numbers(texts):
    nums = set()
    for t in texts:
        nums |= _numbers(t)
    # allow simple derived forms: "5-7" already split; also day counts in weeks? keep strict.
    return nums


_STOP = set("the a an and or of to in on at for by with is are was were be been it this that you your we our can not no if so as from has have will".split())


def _overlap(a: str, b: str) -> int:
    """Content-word overlap. (v2 fix: counting stopwords let unrelated evidence 'contradict' claims, eval S39.)"""
    wa = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if w not in _STOP and len(w) > 2}
    wb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if w not in _STOP and len(w) > 2}
    return len(wa & wb)


@dataclass
class Verdict:
    passed: bool
    claims: list = field(default_factory=list)
    contradicted: list = field(default_factory=list)
    unsupported_numbers: list = field(default_factory=list)
    supported_ratio: float = 1.0
    unbacked_actions: list = field(default_factory=list)

    def feedback(self) -> str:
        parts = []
        for c in self.contradicted:
            parts.append(f'- The claim "{c["claim"]}" CONTRADICTS the evidence: "{c["evidence"]}"')
        if self.unsupported_numbers:
            parts.append(f"- These numbers are not in any tool result or policy section: {', '.join(self.unsupported_numbers)}")
        for u in self.unbacked_actions:
            parts.append(f"- {u}")
        return "\n".join(parts)

    def as_dict(self):
        return {"passed": self.passed, "supported_ratio": round(self.supported_ratio, 3),
                "contradicted": self.contradicted, "unsupported_numbers": self.unsupported_numbers,
                "unbacked_actions": self.unbacked_actions, "claims": self.claims}


_ACTION_CLAIMS = {
    "refund": re.compile(r"(?i)(refund[^.]{0,40}\b(has been|was|is now|is being|have been)\s+(issued|processed|approved|completed|sent)|\bI(?:'ve| have)\s+(issued|processed|approved|refunded)|\b(issued|processed|approved) (your|the|a) (full )?refund)"),
    "cancel": re.compile(r"(?i)(order[^.]{0,30}\b(has been|was|is now)\s+cancel+ed|\bI(?:'ve| have)\s+cancel+ed)"),
}


def action_claims_unbacked(answer: str, actions: list):
    """Claims that something was DONE must be backed by an actual successful tool action."""
    kinds = {a.get("kind") for a in actions or []}
    bad = []
    if _ACTION_CLAIMS["refund"].search(answer) and not ({"refund_processed"} & kinds):
        # "pending approval" phrasing is fine; only claims of completion are checked
        bad.append("Claims a refund was issued/approved, but no refund was actually processed (it may only be pending human approval).")
    if _ACTION_CLAIMS["cancel"].search(answer) and "order_cancelled" not in kinds:
        bad.append("Claims an order was cancelled, but no cancellation happened.")
    return bad


def verify(answer: str, evidence: list, user_texts: list, actions=None, block_on_contradiction: bool = True) -> Verdict:
    evidence = [e for e in evidence if e and e.strip()]
    answer = normalize(answer)
    unbacked = action_claims_unbacked(answer, actions) if actions is not None else []
    allowed = _evidence_numbers(evidence) | _evidence_numbers(user_texts)
    bad_nums = sorted(_numbers(answer) - allowed, key=lambda x: float(x))
    claims_out, contradicted = [], []
    supported = considered = 0
    for c in extract_claims(answer):
        text = c.text.strip()
        if len(text.split()) < 4 or text.endswith("?") or _SKIP_CLAIM.match(text):
            continue
        considered += 1
        cands = sorted(evidence, key=lambda e: _overlap(text, e), reverse=True)[:4] if evidence else []
        best_ent, worst = 0.0, None
        for ev in cands:
            label, score = check_entailment(ev, text)
            lab = str(label).split(".")[-1].upper()
            if lab == "ENTAILMENT":
                best_ent = max(best_ent, score)
            elif (lab == "CONTRADICTION" and score >= SETTINGS.contradiction_threshold and _overlap(text, ev) >= 2
                  and (worst is None or score > worst[1])):
                worst = (ev, score)
        if worst is not None and best_ent < 0.5:
            # Confirm against the combined top evidence, so a claim that merely mentions a
            # different fact (e.g. "placed on" vs "delivered on") is not flagged.
            joint = " ".join(cands[:3])
            jl, js = check_entailment(joint, text)
            jlab = str(jl).split(".")[-1].upper()
            if jlab == "ENTAILMENT":
                best_ent = js
                worst = None
            elif jlab != "CONTRADICTION":
                worst = None
        status = "supported" if best_ent >= 0.5 else ("contradicted" if worst else "neutral")
        if status == "supported":
            supported += 1
        if status == "contradicted":
            contradicted.append({"claim": text, "evidence": worst[0][:240], "score": round(worst[1], 3)})
        claims_out.append({"claim": text, "status": status})
    ratio = supported / considered if considered else 1.0
    blocking_contra = contradicted if block_on_contradiction else []
    return Verdict(passed=not blocking_contra and not bad_nums and not unbacked, claims=claims_out, contradicted=contradicted,
                   unsupported_numbers=bad_nums, supported_ratio=ratio, unbacked_actions=unbacked)
