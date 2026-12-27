# Kestrel Support Guardian

**A customer-support agent that resolves real issues, takes real actions, and does not make things up.**
Built for **Future AGI Hacks** (Geek Room × Future AGI) · **Track 04: Customer support and experience** · solo entry.

> Theme: *AI agents hallucinate. Build ones that don't.* Every reply from this agent is checked by Future AGI evals before the customer sees it, every action goes through a policy engine and (above $150) a human, and every step is traced with Future AGI traceAI.

---

## The problem

Support bots repeat wrong answers, promise refunds they can't give, and make customers type "talk to a human". For an online store (Kestrel Outfitters, a fictional outdoor-gear shop with realistic policies), that has a direct cost:

* **Hallucinated policy** ("electronics have 60 days") means broken promises and angry customers.
* **Hallucinated actions** ("your refund has been issued") or refunds outside policy mean lost money.
* **Missed handoffs** (an injury, a chargeback threat) mean legal and safety risk.

Kestrel Support Guardian handles orders, returns, refunds, price adjustments, cancellations, lost packages and warranty claims end to end. It hands over to a human, with full context, exactly when it should.

## What makes it reliable

| Layer | What it does | Future AGI piece |
|---|---|---|
| **Input guardrail** | Blocks prompt injection, jailbreaks, SQL/shell injection and secrets; redacts card numbers and SSNs before the LLM sees them | `fi.evals.guardrails.scanners` (Jailbreak, CodeInjection, Secrets, Regex PII): local, <10 ms |
| **Identity check** | Order data only comes back when the order number and email match | (tool design) |
| **Deterministic policy engine** | Eligibility, refund amount, deadline and the approval threshold are computed in code, never by the LLM | (tool design) |
| **Human approval** | Refunds above $150 and any policy exception wait in an approval queue; a supervisor approves or denies them in the UI | (agent design) |
| **Grounding verifier** | Before sending, the reply is split into claims. Each claim is NLI-checked against the evidence from this conversation (policy sections + tool facts), every number must appear in the evidence, and every "done" claim (refund issued, order cancelled) must match a real action | `fi.evals` hallucination metrics (`extract_claims`, `check_entailment`, DeBERTa-v3 NLI, local) |
| **Self-repair, then handoff** | A failed draft goes back to the model with the exact problems listed. If it fails again, the agent escalates to a human instead of guessing | – |
| **Tracing** | Every turn is an AGENT span with GUARDRAIL, LLM, TOOL/RETRIEVER and EVALUATOR child spans | `traceAI` (`fi-instrumentation-otel` + `traceai-openai`) |
| **Evals + learning loop** | 40-scenario suite judged with Future AGI `evaluate()`. Failures from the *train* split are distilled into playbook rules, and the gain is measured on the *holdout* split | `ai-evaluation` (`evaluate(..., engine="llm")`, `faithfulness`) |

## Architecture

```mermaid
flowchart TD
    U[Customer message] --> G{Input guardrail<br/>Future AGI scanners}
    G -- injection / secrets --> B[Safe refusal<br/>no LLM call]
    G -- PII --> R[Redact card / SSN]
    G -- clean --> A
    R --> A[Agent loop<br/>OpenAI-compatible LLM<br/>default: TeleAI Xing4.1-Preview]
    P[(Playbook<br/>learned lessons)] --> A
    A <--> T[Tools]
    subgraph T[Tools]
      T1[search_policy<br/>BM25 over policy docs]
      T2[lookup_order<br/>order# + email check]
      T3[check_refund_eligibility<br/>deterministic policy engine]
      T4[submit_refund / apply_price_adjustment<br/>cancel_order / report_lost_package]
      T5[escalate_to_human<br/>ticket with full context]
    end
    T4 -- refund > $150 --> Q[Human approval queue]
    A --> V{Grounding verifier<br/>Future AGI NLI claim check<br/>+ numeric grounding<br/>+ action-claim check}
    V -- pass --> O[Output guard<br/>mask other customers' data] --> C[Reply to customer]
    V -- fail, 1st time --> A
    V -- fail again --> H[Escalate to human<br/>instead of guessing]
    A -. OpenTelemetry spans .-> TR[(traceAI<br/>Future AGI Observe or local JSONL)]
    G -.-> TR
    V -.-> TR
    E[Eval suite: 40 scenarios] --> J[Future AGI evaluate<br/>LLM judge + faithfulness]
    J -- train-split failures --> L[learn.py] --> P
```

## Quick start

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU torch for the local NLI model
pip install -r requirements.txt
cp .env.example .env        # set your LLM endpoint + key (any OpenAI-compatible API)
python run.py               # web demo at http://localhost:8000
```

Other commands (all from `run.py`):

| Command | What it does |
|---|---|
| `python run.py` | Web UI: chat, approval queue, audit log, guardrail and verifier output, live trace tree. Tick "compare: baseline bot" to try the day-one bot |
| `python run.py chat [--baseline]` | Terminal chat |
| `python run.py demo` | Scripted end-to-end run of 4 key scenarios, printing replies, store state and the trace tree |
| `python run.py eval` | Runs the full suite for baseline and guarded_v1 for real, then writes `results/RESULTS.md` |
| `python -m evals.run_evals --variant guarded_v2` | Runs one variant (`baseline`, `guarded_v1`, `guarded_v2`, `guarded_noverify`) |
| `python run.py learn` | Distills failed train-split cases into `data/playbook.json` (review before keeping) |
| `python run.py trace [trace_id]` | Prints a trace as a step-by-step tree |

**LLM provider.** The default is China Telecom TeleAI **Xing4.1-Preview** through its OpenAI-compatible API (`https://api-maas.teleai.com.cn/v1`). Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY_ENV` to use OpenAI, DeepSeek, Groq, vLLM, Ollama or any other OpenAI-compatible endpoint. No key is ever in the code: the key is read from the env var named by `LLM_API_KEY_ENV`.

**Future AGI platform keys (optional).** Everything above runs locally with no Future AGI account:
* **Evals:** local NLI metrics plus `evaluate(engine="llm")` with your own LLM as the judge.
* **Guardrails:** local scanners.
* **Traces:** written to `traces/spans.jsonl` and shown in the UI and CLI.

Set `FI_API_KEY` and `FI_SECRET_KEY` (or `FI_BASE_URL` for a self-hosted [future-agi](https://github.com/future-agi/future-agi)) and the same spans also go to **Future AGI Observe** through `fi_instrumentation.register(project_type=OBSERVE)`. Setting `JUDGE_MODEL=turing_flash` switches the eval judge to Future AGI's hosted Turing evaluator.

## Results (real runs against Xing4.1-Preview)

RESULTS_PLACEHOLDER

## How it avoids hallucinating (one paragraph)

HALLUCINATION_PARAGRAPH

## Things we fixed because a trace or eval showed they were wrong

FIXES_PLACEHOLDER

## Repository map

```
run.py                       one entry point (web | chat | demo | eval | learn | report | trace)
kestrel_support/
  agent.py                   agent loop, self-verify, repair, handoff; baseline vs guarded modes
  tools.py                   tool schemas + implementations (identity check, refunds, approvals, handoff)
  policy.py                  deterministic policy engine (eligibility, amounts, deadlines, approval limit)
  verifier.py                grounding verifier on Future AGI NLI hallucination primitives
  guards.py                  Future AGI guardrail scanners + PII redaction + output masking
  tracing.py                 traceAI setup (Future AGI Observe or local JSONL) + trace tree renderer
  kb.py                      policy knowledge base + BM25 retrieval
  playbook.py                learned lessons store
  web.py, static/index.html  stdlib web demo with human approval queue
data/kb/*.md                 store policies (returns, shipping, warranty, pricing, orders/account, escalation)
data/orders.json, catalog.json  mock order system
data/playbook.json           lessons learned from train-split eval failures
evals/make_scenarios.py      40 scenarios -> evals/scenarios.json
evals/run_evals.py           runner: hard checks + hallucination audit + Future AGI faithfulness + LLM judge
evals/judge.py               Future AGI evaluate(engine="llm") judge
evals/learn.py               self-improvement loop
evals/report.py              results/RESULTS.md + results/summary.json
results/                     raw per-scenario records, summaries, history of earlier runs
traces/sample_trace.*        one full traced run (JSON spans + rendered tree)
docs/                        demo video script, hallucination paragraph
```

## Limitations (honest)

* The store, orders and policies are realistic but fictional. A production deployment would swap `data/` for a real order API and help center.
* The LLM judge is the same model family as the agent (Xing4.1-Preview), so it may share blind spots. Hard checks (store state, refunds actually issued, forbidden content) are deterministic and independent of the judge. Use `JUDGE_MODEL=turing_flash` with a Future AGI key for an independent judge.
* NLI is weak on numbers ("60 days" can be "entailed" by "30 days"). That is why numeric grounding is a separate deterministic check.
* Each verifier pass adds CPU time (local DeBERTa). On a laptop CPU a turn takes about 5–20 s with the Xing API.
