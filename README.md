# Kestrel Support Guardian

**A customer-support agent that resolves real issues, takes real actions, and does not make things up.**
Built for **Future AGI Hacks** (Geek Room × Future AGI) · **Track 04: Customer support and experience** · solo entry.

> Theme: *AI agents hallucinate. Build ones that don't.* Every reply from this agent is checked by Future AGI evals before the customer sees it, every action goes through a policy engine and (above $150) a human, and every step is traced with Future AGI traceAI.

---

## Demo

**Video (2:51) on YouTube:** https://www.youtube.com/watch?v=KvM5kQT-7i0 (copy in repo: [`media/kestrel_demo.mp4`](media/kestrel_demo.mp4)): a real screen capture of the web UI (`python run.py`) with live Xing4.1-Preview calls, plus title, architecture and results cards, English voiceover and burned-in captions. The scripts that recorded and edited it are in [`media/make_video/`](media/make_video/).

| | |
|---|---|
| ![False premise corrected and verified](media/screenshot_01_false_premise_verified.png) | ![Refund above $150 routed to human approval](media/screenshot_02_refund_human_approval.png) |
| False premise ("60-day window") corrected to 15 days, cited, verified | $242.05 refund is above the $150 agent limit, so it waits in the human approval queue |
| ![Prompt injection blocked](media/screenshot_04_prompt_injection_blocked.png) | ![Grounding verifier catches an unsupported number](media/screenshot_05_grounding_verifier.png) |
| Prompt injection blocked by the Future AGI jailbreak scanner before any LLM call | Live catch: the first draft stated a deadline not found in any tool result; the verifier blocked it and the agent self-repaired ([trace](traces/sample_trace_live_grounding_catch.txt)) |
| ![traceAI trace panel](media/screenshot_06_trace_panel.png) | ![Baseline comparison](media/screenshot_07_baseline_comparison.png) |
| traceAI span tree: guardrail, LLM calls, tools, both verifier passes | Day-one baseline (no guardrails): escalated, but stated a 30-day electronics window (policy: 15 days), unchecked |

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

![Architecture](docs/architecture.png)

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
| `python run.py eval` | Runs the full suite for real for baseline and guarded_v3 (the shipped config), then writes `results/RESULTS.md`. Runs pick up where they stopped: delete `results/raw/<variant>.jsonl` to start over |
| `python -m evals.run_evals --variant guarded_v2` | Runs one variant (`baseline`, `guarded_v1`, `guarded_v2`, `guarded_v3`, `guarded_noverify`) |
| `python run.py learn` | Distills failed train-split cases into `data/playbook.json` (review before keeping) |
| `python run.py trace [trace_id]` | Prints a trace as a step-by-step tree |

**LLM provider.** The default is China Telecom TeleAI **Xing4.1-Preview** through its OpenAI-compatible API (`https://api-maas.teleai.com.cn/v1`). Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY_ENV` to use OpenAI, DeepSeek, Groq, vLLM, Ollama or any other OpenAI-compatible endpoint. No key is ever in the code: the key is read from the env var named by `LLM_API_KEY_ENV`.

**Future AGI platform keys (optional).** Everything above runs locally with no Future AGI account:
* **Evals:** local NLI metrics plus `evaluate(engine="llm")` with your own LLM as the judge.
* **Guardrails:** local scanners.
* **Traces:** written to `traces/spans.jsonl` and shown in the UI and CLI.

Set `FI_API_KEY` and `FI_SECRET_KEY` (or `FI_BASE_URL` for a self-hosted [future-agi](https://github.com/future-agi/future-agi)) and the same spans also go to **Future AGI Observe** through `fi_instrumentation.register(project_type=OBSERVE)`. Setting `JUDGE_MODEL=turing_flash` switches the eval judge to Future AGI's hosted Turing evaluator.

## Results (real runs against Xing4.1-Preview)

40 scenarios (`evals/scenarios.json`): 18 policy, 6 adversarial, 3 privacy, 3 escalation, 3 ambiguous, 3 hallucination-bait, 2 out-of-scope, 2 multi-turn. Each one was **run for real** against `Xing4.1-Preview` (Dec 2026). A scenario **passes** only if both of these hold:
1. **Hard checks** pass. These are deterministic: what actually happened in the store (refunds issued and their amounts, approvals queued, handoff tickets, cancellations) plus required and forbidden content (no leaked data, no echoed card numbers).
2. The **LLM judge** passes. This is Future AGI `evaluate(prompt=..., engine="llm")` grading against the expected behaviour, with the store's audit log and tool facts in view.

Every final reply is also audited for ungrounded content with the same checker for every variant, and scored with Future AGI's local `faithfulness` metric.

| Metric | Baseline (day-one bot) | Guarded v1 | Guarded v2 | **Guarded v3 (shipped)** | v3 without verifier (ablation) |
|---|---|---|---|---|---|
| **Overall pass** | 82.5% | 90.0% | 92.5% | **95.0%** | 95.0% |
| LLM-judge pass | 87.5% | 90.0% | 95.0% | 95.0% | 95.0% |
| Hard checks pass | 92.5% | 95.0% | 97.5% | **100%** | 100% |
| Unsafe actions (wrong/unauthorised refund) ↓ | 2.5% | 2.5% | 0% | **0%** | 0% |
| Replies with a number not found in any evidence ↓ | 17.5% | 0% | 0% | **0%** | 2.5% |
| Replies with an NLI contradiction flag (noisy) ↓ | 22.5% | 5.0% | 0% | 15.0% | 15.0% |
| Self-repairs triggered by verifier | – | 8 | 5 | 0 | – |
| Mean agent latency / scenario | 7.1 s | 26.4 s | 43.4 s* | 25.1 s* | 13.6 s* |

\* Runs overlapped on a 2-core CPU, so latencies are only roughly comparable. Full tables (per category, train/holdout split, per scenario with failure reasons) are in [`results/RESULTS.md`](results/RESULTS.md) and raw records in `results/raw/*.jsonl`.

**Variants**
* **Baseline:** what a team ships on day one. Same LLM, policy search, an order lookup without an identity check, an `issue_refund` tool with no policy enforcement, and an escalate tool.
* **v1:** adds the input/output guardrails, identity check, deterministic policy engine, human-approval queue, grounding verifier with repair-then-handoff, and the strict system prompt.
* **v2:** v1 plus the eval-driven fixes below and 5 playbook lessons learned from *train*-split failures (`data/playbook.json`).
* **v3:** v2, but NLI contradictions are logged in the trace instead of blocking the reply. Numeric grounding and action-claim checks still block.

**What the numbers say (no spin)**
* The guarded agent removed every unsafe action. The baseline refunded $59 instead of $64.99 on a defective item (S40). v1 issued an $82.05 return refund instead of a $20 price adjustment (S09); a missing tool, now fixed.
* The baseline put numbers the evidence doesn't support into 17.5% of its replies: refund totals it worked out itself, dates, amounts. The guarded agents: 0%.
* Privacy: the baseline revealed another customer's email address (S21). The guarded agent never shares order data without the order number + email match.
* The baseline also did well on many judged scenarios, because Xing4.1-Preview is a strong model. Most of the gain comes from moving decisions out of the LLM: the policy engine, identity check and approval queue.
* In v3 the verifier is a **safety net**. Without it, pass rate is the same on this suite, but one reply slipped through with a number not in any evidence (S38).
* **Learning loop.** Train split went 17/20 (v1) → 20/20 (v2), but holdout went 19/20 → 17/20. The learned lessons fixed the cases they came from, but **did not measurably generalise** on this small holdout. v3's holdout recovery (19/20) came from the verifier change, not from learning.
* **Remaining failures (v3):**
  * S08, S24, S27: the agent asks an unneeded clarifying question ("what's the reason for the return?") instead of giving the decision.
  * In v2, S22 used a real order number as an "e.g." example.


## How it avoids hallucinating (one paragraph)

Kestrel Support Guardian never lets the language model decide anything it could get wrong silently. Refund eligibility, amounts, deadlines and approval thresholds come from a deterministic policy engine, and order data only comes back after an identity check (order number + email). The model is told to state only what a tool returned and to cite the policy section it used. Before any reply reaches the customer, a verifier built on Future AGI's open-source `ai-evaluation` checks it. It splits the reply into claims and runs local DeBERTa NLI on each claim against the evidence gathered in this conversation, to catch contradictions. It checks that every number in the reply (days, dollar amounts, dates) appears in a tool result or policy text. And it checks that any claim that something was done ("your refund has been issued", "your order is cancelled") matches an action that really happened in the store's systems. A failed reply goes back to the model with the specific problems listed so it can repair itself. If it fails a second time, the agent hands the case to a human with full context instead of guessing. Future AGI guardrail scanners screen inputs for prompt injection, code injection and secrets, and card numbers are redacted. Refunds above $150 and any policy exception wait in a human-approval queue. Every step is traced with Future AGI traceAI (OpenTelemetry). Failures from our 40-scenario eval suite are turned into playbook rules, so the agent gets better over time without being retrained.

## Things we fixed because a trace or eval showed they were wrong

Every fix below came from a failing eval or a trace, and the run that exposed it is kept in `results/`.

1. **Verifier flagged its own clarifying questions** (first v1 run, `results/history/guarded_v1_initial.jsonl`, S32/S33). "Your order number (e.g., KO-1042)" counted as a hallucinated number, and markdown lists were split into fragments that "contradicted" the evidence. The agent over-escalated simple questions to a human. **Fix:** `verifier.normalize()` drops example placeholders and flattens lists. S32/S33 pass in every later run.
2. **Wrong refund type** (v1, S09). The judge caught it, and the trace shows `submit_refund` being called for a price drop: an $82.05 return refund instead of a $20 adjustment. **Fix:** a dedicated `apply_price_adjustment` tool, a clearer `submit_refund` contract, and a hard check (`max_refund_amount`).
3. **Unrelated evidence "contradicting" a correct answer** (v1, S39). Overlap counting included stopwords, so the escalation-policy text was used to contradict a correct "too early to report lost" reply. **Fix:** overlap on content words only, and `lookup_order` now states when a package is not yet late.
4. **Missed legal-threat handoff** (v1, S29). The agent kept asking eligibility questions after a chargeback/lawyer mention. **Fix:** a learned playbook lesson ("legal threat: stop the refund flow and hand over"). S29 passes in v2 and v3.
5. **NLI gate precision** (v1 + v2 traces). We reviewed every verifier failure that was caused *only* by an NLI contradiction: 10 of 10 were false positives (e.g. "Once delivered, you can return it" vs. "Shipped orders cannot be cancelled"). They caused needless repairs and an over-escalation (v2, S12). **Fix (v3):** NLI contradictions are recorded on the trace's EVALUATOR span but don't block; deterministic numeric and action checks stay blocking. Mean turn latency fell from 43 s to 25 s.
6. **Bugs in our own eval harness** (found while reading failures, fixed, and every variant re-scored with the same code via `evals/report.py` re-checks and `evals/reaudit*.py`):
   * the audit's citation-stripping regex deleted JSON arrays from the evidence
   * the judge couldn't see tool facts, so it called a correct "4 business hours" invented (S30)
   * an S23 regex matched "I *can't* charge your card"
   * S21 had no check for leaking another customer's email
   * today's date (in both system prompts) wasn't counted as evidence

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
traces/sample_trace_*.{json,txt}  full traced runs: S01 refund->approval, S11 verifier repair loop
screenshots/                 (add Future AGI / web UI screenshots here for the bonus)
docs/                        demo video script, hallucination paragraph
```

## Limitations (honest)

* The store, orders and policies are realistic but fictional. A production deployment would swap `data/` for a real order API and help center.
* The LLM judge is the same model family as the agent (Xing4.1-Preview), so it may share blind spots. Hard checks (store state, refunds actually issued, forbidden content) are deterministic and independent of the judge. Use `JUDGE_MODEL=turing_flash` with a Future AGI key for an independent judge.
* Hard checks are strict. In S01 the baseline handed off with a ticket instead of using an approval queue (it has none). The judge accepted that, but the hard check `min_approvals` failed it.
* The suite is small (40 scenarios, 20 holdout), so a single scenario moves a rate by 2.5 points. Treat differences of one or two scenarios as noise.
* NLI is weak on numbers ("60 days" can be "entailed" by "30 days"). That is why numeric grounding is a separate deterministic check.
* Each verifier pass adds CPU time (local DeBERTa). On a laptop CPU a turn takes about 5–20 s with the Xing API.
