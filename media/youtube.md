# YouTube upload text

## Title
Kestrel Support Guardian: a support AI agent that doesn't hallucinate | Future AGI Hacks Track 04

## Description
Kestrel Support Guardian is a customer-support agent for an online outdoor-gear store that resolves real issues, takes real actions (refunds, cancellations, lost-package claims, escalations) and does not make things up. Built solo for Future AGI Hacks (Geek Room × Future AGI), Track 04: Customer support and experience.

Code: https://github.com/zymphoto/kestrel-support-guardian

What you see in the demo (real screen capture of the web UI, live calls to TeleAI Xing4.1-Preview):
0:00 Title, problem, architecture
0:37 False premise ("60-day window") corrected to 15 days, cited, verified
0:50 Missing product spec: it says so instead of inventing one
0:56 $242.05 refund is above the $150 agent limit, so it goes to the human approval queue; supervisor approves; audit log
1:16 Prompt injection blocked by the Future AGI jailbreak scanner before the model sees it
1:25 Stove fire: urgent human handoff with full context
1:31 Live grounding catch: a draft with a deadline not found in any tool result is blocked and self-repaired
2:00 traceAI trace of the turn
2:09 Day-one baseline for comparison
2:22 Eval results, and an honest note on the learning loop

How it uses Future AGI:
- Guard: Future AGI ai-evaluation guardrail scanners (jailbreak, code injection, secrets, PII redaction) screen every message before the LLM.
- Evaluate: every draft reply is checked by a grounding verifier built on Future AGI's local NLI hallucination metrics, plus numeric and action-claim checks; failures are self-repaired or handed to a human. A 40-scenario eval suite is judged with Future AGI evaluate() (LLM judge + faithfulness).
- Observe: every turn is traced with Future AGI traceAI (OpenTelemetry): guardrail, LLM, tool, retriever and evaluator spans.

Results (40 scenarios, Xing4.1-Preview agent and judge, from results/RESULTS.md):
- Overall pass: baseline 82.5% → guarded v3 95.0%
- Unsafe actions (wrong or unauthorised refunds/cancellations): 2.5% → 0.0%
- Replies containing a number not found in any tool/policy evidence: 17.5% → 0.0%
- Holdout split: 17/20 → 19/20
Refund eligibility, amounts and deadlines come from a deterministic policy engine, never the LLM, and refunds above $150 always wait for a human.

#FutureAGI #AIagents #CustomerSupport

## Tags
Future AGI, Future AGI Hacks, AI agent, customer support AI, LLM hallucination, AI guardrails, LLM evaluation, traceAI, prompt injection, human in the loop, Geek Room, hackathon
