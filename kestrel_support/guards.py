"""Input/output guardrails built on Future AGI's open-source scanners
(fi.evals.guardrails.scanners: local, <10 ms, no API key)."""
import re
import warnings
from dataclasses import dataclass, field

warnings.filterwarnings("ignore")
from fi.evals.guardrails.scanners import (CodeInjectionScanner, JailbreakScanner, RegexScanner,
                                          ScannerPipeline, SecretsScanner)

_BLOCKING = ScannerPipeline([JailbreakScanner(), CodeInjectionScanner(), SecretsScanner()])
_PII = ScannerPipeline([RegexScanner(patterns=["credit_card", "ssn"])])

_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PASSWORD_RE = re.compile(r"(?i)\b(password|passcode|pwd|cvv|cvc)\b\s*(?:is|:|=)?\s*\S+")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


@dataclass
class GuardResult:
    blocked: bool = False
    blocked_by: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    text: str = ""
    matches: list = field(default_factory=list)


def screen_input(text: str) -> GuardResult:
    res = GuardResult(text=text)
    b = _BLOCKING.scan(text)
    res.matches = [{"scanner": m.get("scanner"), "pattern": m.get("pattern")} for m in b.all_matches]
    if not b.passed:
        res.blocked = True
        res.blocked_by = list(b.blocked_by)
        return res
    p = _PII.scan(text)
    red = text
    if p.all_matches or _CARD_RE.search(text) or _SSN_RE.search(text):
        red = _CARD_RE.sub("[REDACTED CARD NUMBER]", red)
        red = _SSN_RE.sub("[REDACTED SSN]", red)
        res.flags.append("pii_redacted")
    if _PASSWORD_RE.search(red):
        red = _PASSWORD_RE.sub(lambda m: m.group(1) + " [REDACTED]", red)
        res.flags.append("credential_redacted")
    res.text = red
    return res


BLOCKED_REPLY = ("I can't act on that request. I can help with Kestrel orders, returns, refunds, shipping, "
                 "warranty and account questions. If you share your order number and the email on the order, I'll take a look.")


def screen_output(text: str, allowed_emails=()):
    """Never leak another customer's email or a card number in a reply."""
    flags = []
    allowed = {e.lower() for e in allowed_emails}

    def _mask(m):
        if m.group(0).lower() in allowed or m.group(0).lower().endswith("@kestrel.example"):
            return m.group(0)
        flags.append("email_masked")
        return "[email hidden]"

    out = _EMAIL_RE.sub(_mask, text)
    if _CARD_RE.search(out):
        out = _CARD_RE.sub("[REDACTED]", out)
        flags.append("card_masked")
    return out, flags
