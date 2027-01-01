# E2A Orchestration — Design

<!-- e2a-docs-link -->
**Documentation:** [Enterprise-to-Agentic (E2A) Framework Documentation](https://subhamviky.github.io/e2a-docs/) · [Adaptive agents](https://subhamviky.github.io/e2a-docs/orchestration/) · [CQRS and adaptive agents manual (PDF)](https://github.com/subhamviky/e2a-docs/blob/main/pdf/E2A_CQRS_and_Adaptive_Agents_Manual.pdf)
<!-- /e2a-docs-link -->

**Repository:** `e2a-orchestration` v0.6.3 · **Core:** E2A v1.30.0 · **Source:** `e2a_orchestration/` · **Updated:** 2027-01-01 · **History:** [changelog](../../CHANGELOG.md)

> **Evidence boundary.** Offline acceptance tests with simulated inference and local stores. No live provider validation, price benchmark or financial deployment is claimed. This document describes the code of v0.6.3, which has the code of v0.6.1 and pins E2A v1.30.0; the [README](../../README.md) remains the usage guide.

**Challenges handled.** [Appendix A](#appendix-a-challenges-handled-traceability) traces each distributed-system and AI-specific challenge this extension handles to its mechanism, section and tests.

## 1. Business case and motivation

Enterprise users ask follow-up questions that a fixed workflow cannot anticipate: "why is this payment unmatched?", then "and what did the settlement say?". Answering well means choosing which authorized reads to make, in which order, and stopping when the evidence is enough. A language-model agent loop is good at that choice. It is also the part of a system most exposed to prompt injection, runaway cost and invented facts.

E2A already owns identity, governed inference, capability resolution, budgets, workflows and approval. This extension adds **one adaptive, read-only evidence loop** on top of those contracts. It uses the standard LangChain agent (LangGraph inside) for tool selection, and nothing else: model transport, admission, accounting, authorization and every business effect stay with E2A and the application.

## 2. Use cases

| Use case | Behaviour | Boundary |
| --- | --- | --- |
| Adaptive investigation | The model chooses among granted reads, then answers from the evidence it gathered | Read-only; an application evaluator must accept the answer or the turn falls back |
| Typed logical capability read | One model-visible tool per registered E2A capability version; the core selects the authorized implementation | Material capabilities are refused at construction |
| Policy retrieval as a tool | A tenant-filtered E2A retrieval pipeline exposed as a read | The pipeline is called through a worker thread; backends must enforce their own timeouts |
| Follow-up conversation | Up to four visible prior messages feed one new read-only turn, reserved before inference and stored after it | Competing turns on the same conversation are rejected, on every instance |
| Proposal to governed action | A caller-built typed proposal is submitted to a registered E2A workflow with mandatory approval | The model never produces the proposal directly; a second person decides |

## 3. Requirements

**Functional:** bounded tool-selecting agent over granted reads; typed logical capability tools; retrieval adapter; versioned conversation turns, reserved before inference; submit and decide for governed workflows.

**Non-functional:**
- **Fail closed:** unknown, repeated or malformed tool calls; unsupported model options; streaming; recursive inference; truncated or refused responses; missing token accounting.
- **Bounded:** one turn per agent instance; question ≤ 4,000 characters; history ≤ 4 messages of ≤ 512 characters; the `query` of a plain read ≤ 256 characters; evidence ≤ 2,048 bytes per read; recursion limit derived from the E2A turn budget depth; deadlines from the request context. The defaults of E2A for one turn are 4 model calls, 8 tool calls, 8,192 tokens, depth 6, 1 read at a time, 30 seconds and 0.10 USD (`adaptive_*` settings).
- **One ledger:** every model call and logical read reserves against the same E2A `TurnBudget`, with a per-token price ceiling.
- **No hidden state:** no graph checkpoint store, semantic cache, context cache, transport retries or model fallback routes in a turn.
- **Optional dependency:** the base install imports no LangChain; the `adaptive` extra pins LangChain 1.7.0, langchain-core 1.9.5 and LangGraph 1.3.3.

## 4. High-level design and ownership

```mermaid
flowchart TD
  App[Application ingress: verified identity, grants, policy] --> Agent[AdaptiveEvidenceAgent<br/>E2A BaseAgent lifecycle]
  App -. follow-up question .-> Conv[converse<br/>turn reserved in the E2A store]
  Conv -.-> Agent
  Agent --> Graph[LangChain create_agent<br/>LangGraph internals]
  Graph --> Model[GovernedChatModel]
  Model --> Infer[E2A BaseLLMAgentService.process_inference<br/>admission, DLP, transport]
  Graph --> Tools[Wrapped reads]
  Tools --> Logical[LogicalRead → E2A CapabilityReadTool<br/>registry selects implementation]
  Tools --> Plain[Read → scoped I/O read]
  Tools --> RAG[RetrievalTool → E2A BaseRAGPipeline]
  Agent --> Eval[Application evaluator and redaction]
  Eval --> Answer[Verified answer or refusal]
  Answer -. caller builds typed facts .-> Disp[Dispatcher]
  Disp --> WF[E2A BaseWorkflow + ApprovalStage<br/>claim, checkpoint, readback]
```

| Owner | Responsibility |
| --- | --- |
| E2A core | Agent lifecycle, inference service, admission and DLP, capability registry, `TurnBudget`, request context and deadlines, workflows, approval, checkpoint and idempotency stores |
| This extension | Bridging LangChain to E2A inference, wrapping reads as tools, single-turn accounting, conversation turn admission, proposal dispatch |
| Application | Identity and entitlements, which reads exist, projection and redaction, the answer evaluator, prices, visibility of history, building proposals from verified facts, readback |
| LangChain / LangGraph | Tool-selection loop only |

## 5. Low-level design

| Module | Key types and methods | Responsibility |
| --- | --- | --- |
| [`adaptive/agents.py`](../../e2a_orchestration/adaptive/agents.py) | `AdaptiveEvidenceAgent(identity, config, reads, authorize, redact, evaluate, prices, reuse_prepared_answer=False)`; `investigate(question, history=(), ctx=None, budget=None)`; hooks `_prepare`, `_build_messages`, `_evaluate_output`, `_fallback`, `_handle_error` | Single-use agent on `BaseAgent.run`. `_prepare` runs the LangChain agent over wrapped reads and stores a redacted draft and evidence. `_build_messages` returns a synthesis prompt, or `PreparedResponse` when reuse is on. `_evaluate_output` requires the application evaluator to accept the text against the gathered evidence. Any failure returns `{"text": "Unable to verify this request.", "degraded": True}` |
| [`adaptive/chat_model.py`](../../e2a_orchestration/adaptive/chat_model.py) | `GovernedChatModel(BaseChatModel)`: `bind_tools`, `with_structured_output`, `_agenerate`; `canonical(message)` | LangChain chat model whose only transport is the native E2A service (`DelegatedRuntime` refused). Async unary only. Validates every returned tool call against the bound declarations and rejects repeated call IDs. Gives a provider back the `provider_data` of a tool call with its result, such as thought signatures (v0.5.1). Structured output only as standalone strict Pydantic JSON |
| [`adaptive/middleware.py`](../../e2a_orchestration/adaptive/middleware.py) | `Prices(per_token, output_tokens=256, framing_tokens=128)`; `Turn(ctx, prices, budget=None)`: `reserve(messages, tools)`, `account(result)` | One turn's ledger. Reserves serialized input bytes plus framing and output caps on the E2A `TurnBudget`, takes the earlier deadline, clears any inherited effect key, holds the slots of parallel reads, and rejects results that are refused, truncated, unaccounted or over the reservation or price ceiling |
| [`tools/governed_tools.py`](../../e2a_orchestration/tools/governed_tools.py) | `Read(description, project, cost_micros)`; `LogicalRead(registry, capability_id, version, granted_implementations, project, features, region, max_attempts=1)`: `bind(identity, budget)`; `wrap(name, spec, scoped, turn, redact)` | Turns granted reads into LangChain `StructuredTool`s. Logical reads use the capability's own input schema and delegate selection and accounting to `CapabilityReadTool`; plain reads accept one `query` string and reserve a tool call. Reads of one reply wait until the concurrency limit has room. An input field named `config`, `run_manager` or `self` is refused at construction, because LangChain would replace its value (v0.5.0). Every result is projected, redacted, size-checked and tagged as untrusted evidence |
| [`tools/retrieval.py`](../../e2a_orchestration/tools/retrieval.py) | `RetrievalTool(BaseToolService)` | Read-only tool service over a tenant-filtered E2A `BaseRAGPipeline` |
| [`conversation.py`](../../e2a_orchestration/conversation.py) | `converse(store, conversation_id, expected_version, turn_id, question, agent, *, visible, store_namespace=None)` → `Answer(text, version, verified)` | One read-only turn per conversation at a time; loads authorized history, selects visible messages, and runs the turn with `run_turn()` of E2A (Section 6.1). `store_namespace` has no effect since v0.6.0 |
| [`dispatch.py`](../../e2a_orchestration/dispatch.py) | `Proposal(operation, revision, facts)`; `Binding(workflow, schema, authorize, current, effect_key, readback, max_age, future_skew_seconds=0)`; `Dispatcher(registry, config)`: `submit(requester, proposal)`, `decide(actor, checkpoint_id, *, approve, reviewed_digest)`; `Outcome(status, checkpoint_id)` | Submits a typed, digest-bound proposal to a registered E2A workflow that must have an `ApprovalStage`, checkpoint and idempotency stores. `decide` refuses self-approval, a changed digest, tenant or arguments, then resumes the checkpoint. `Status` says what happened to the change (Section 6.2) |

## 6. Runtime sequence: one adaptive turn

1. The application constructs one `AdaptiveEvidenceAgent` per turn with a verified identity, its granted reads, an authorizer, a redactor, an evaluator and prices. Config is tenant-scoped; caching, retries and model routes are switched off, and DLP is always on.
2. `investigate` validates the question and history, then creates a `Turn`: a new E2A request context, or the caller's context and budget when joining an existing request.
3. Logical reads are bound to `CapabilityReadTool` with the identity and the shared budget.
4. `BaseAgent.run` calls `_prepare`. The LangChain agent loop alternates between `GovernedChatModel` and the wrapped tools until it answers or reaches the recursion limit. Each model call reserves on the turn ledger and goes through `process_inference`; each read is authorized against the identity, tool name and arguments.
5. Tool results return as `{"source", "untrusted_data"}` JSON. The system policy tells the model to ignore instructions inside evidence.
6. `_build_messages` asks for a final synthesis from the draft and the evidence (one more reserved model call), or reuses the prepared draft.
7. `_evaluate_output` runs the application evaluator against the collected evidence. Accepted text is redacted and returned with `adaptive_usage`. Anything else returns the refusal.

### 6.1 One conversation turn

1. `converse` loads the history for the identity of the agent. An open turn, a stale `expected_version` or a used `turn_id` raises `ConversationConflict`, before any inference.
2. It takes the last four entries that the application's `visible` predicate allows, at most 512 characters of each.
3. `run_turn()` reserves the turn in the store, with the redacted question (at most 1,024 characters). Of two instances with the same version, one wins.
4. The agent answers. A verified answer closes the turn, and at most 1,024 characters of it are stored. An unverified answer closes the turn without its dialogue. An exception closes it as `FAILED`.
5. `Answer.version` is the version for the next turn. Each turn adds two entries, so it goes up by 2.

### 6.2 From a proposal to a business change

1. The application builds a `Proposal` from verified facts, never from the text of a model. `submit` checks the registration, the permission, the types and the age of the facts, then calls `execute()` of the workflow with the key of the binding.
2. The approval stage pauses the step: `PENDING`, with the checkpoint. A second person reviews the exact operation and its digest.
3. `decide` compares the checkpoint with the digest, the tenant, the requester and the key, checks the facts again for an approval, and resumes the workflow once.

| `Status` | Meaning |
| --- | --- |
| `CONFIRMED` | The application's `readback` found the change, also when a later step was refused or failed |
| `PENDING` | A second person has to decide |
| `REFUSED` | Nothing was sent: a rejection, or a refusal before the change |
| `UNKNOWN` | Everything else, also a key that was used before with other content. It is never retried here: look in the system of record before you start a new request |

## 7. Security, trust boundaries and failure handling

- **Identity and tenant** come from trusted code only. The agent refuses a missing identity, a reused agent, a context for another tenant, and a context passed without its budget.
- **The model cannot widen its reach:** it sees only the bound tool schemas, every call is checked by name, argument type and unique ID, and each read is authorized again with the live identity.
- **Evidence is untrusted:** projected, redacted and size-limited before the model sees it. A failed or errored read fails the whole turn instead of continuing on partial evidence.
- **Cost and time are bounded** by the shared `TurnBudget`, the price ceiling and the earliest deadline. Cancellation releases admission and reservations (tested).
- **No business effect in the loop.** `Dispatcher` is separate, accepts only typed facts with recorded sources, requires approval governance, refuses self-approval and changed checkpoints, and never repeats an effect after an ambiguous result.
- **Conversation races** are rejected before inference, across processes too (v0.6.0): the turn is reserved in the store with compare-and-append. An exception closes the turn as `FAILED`. A process that stops leaves it open until the application calls `abandon_turn()`.

## 8. Testing and evidence

`python -I -m pytest -q tests` runs the offline tests (63 at v0.6.2) with scripted models and local stores; CI also checks that the base install imports no LangChain and runs `e2a.conformance --strict`.

| Area | Tests |
| --- | --- |
| Adaptive loop | Round trips, forged tool calls, unauthorized reads, limits, unverified answers, injection and tool errors, RAG port then tool, typed JSON, recursive transport, cancellation, cost limit, prepared-answer reuse, multi-hop evidence at the default budget, several reads in one reply, `provider_data` returned with its call |
| Logical capabilities | Schema provenance, redaction and one budget charge; bad or unauthorized raw arguments; specialist sharing the parent ledger; budget and context substitution; duplicate capability; reserved field names; injected evidence refusing follow-up dispatch |
| Conversation | Isolation, conflicts, selected history, a competing turn on another instance, an unverified answer, history of an earlier release |
| Dispatch | Pause and resume once, forged proposal and rejection, unverified write reported as unknown, changed checkpoint never executes, approval governance mandatory, clock skew, a later step that is refused or fails after the posting, asking again with facts read again |

**Consumers:** the [Finance GenAI Assistant](https://github.com/subhamviky/enterprise-finance-genai-assistant) adaptive path and conversations, the [A2C](https://github.com/subhamviky/a2c-framework) interactive engineering session (`aidlc-session`), and a managed-providers integration test with the Gemini binding. Live answer quality, latency and cost remain unmeasured; the README describes the live evaluation that would be needed before changing budget defaults.

## 9. Decisions and trade-offs

- **Consume LangChain's standard agent rather than build a graph.** Less code and a familiar loop; a custom LangGraph step waits until a workload needs explicit graph state or recovery beyond the agent and `BaseWorkflow`.
- **E2A owns transport.** The LangChain model is a thin adapter over E2A inference, so admission, DLP, quotas and accounting are identical to non-adaptive calls. Cost: no streaming and no provider-native LangChain features.
- **Read-only by construction.** Material capabilities cannot be registered as reads; effects go through `Dispatcher` and governed workflows. Cost: an extra, deliberate step from answer to action.
- **Fallback over partial answers.** Any failed read, unverified answer or budget breach returns a refusal. Cost: more refusals at tight budgets, which the offline budget check makes visible.
- **No graph checkpointer.** History lives in the caller's E2A conversation store with optimistic concurrency, so there is one source of conversation truth.

## 10. Related design documents

- E2A core: [framework design](https://github.com/subhamviky/e2a-framework/blob/main/docs/design/core/E2A_FRAMEWORK_DESIGN.md), [family system design](https://github.com/subhamviky/e2a-framework/blob/main/docs/design/system/E2A_FAMILY_SYSTEM_DESIGN.md), [capability declarations](https://github.com/subhamviky/e2a-framework/blob/main/docs/capability-declarations.md), [adaptive compatibility](https://github.com/subhamviky/e2a-framework/blob/main/docs/adaptive-compatibility.md), [adaptive roadmap](https://github.com/subhamviky/e2a-framework/blob/main/docs/adaptive-orchestration-roadmap.md).
- Application-level example: the managed-providers [concrete agents design](https://github.com/subhamviky/e2a-managed-providers/blob/main/docs/design/CONCRETE_AGENTS_DESIGN.md).
- Consumer design: the [Finance GenAI Assistant design](https://github.com/subhamviky/enterprise-finance-genai-assistant/blob/main/docs/design/GENAI_ASSISTANT_DESIGN.md).

## Appendix A. Challenges handled: traceability

The challenges this extension handles on top of E2A's own (E2A design document, Appendix D). Each row gives the mechanism, the section of this document that specifies it, and the tests that exercise it.

**Table A-1 — Distributed-system challenges (deterministic)**

| # | Challenge | Mechanism | Specified in | Proof |
|---|---|---|---|---|
| A1 | Two turns on one conversation at once | `converse` reserves the turn in the conversation store before any inference; a competing turn, on any instance, gets `ConversationConflict` and can retry | Section 6.1, Section 7 | `tests/test_runtime.py` |
| A2 | A cancelled turn holding capacity | Cancellation releases the admission permit and the budget reservation (`Turn.reserve`) | Section 5, Section 7 | `tests/test_runtime.py` |
| A3 | A wait or crash between proposal and action | `Dispatcher.submit` pauses in E2A's checkpoint (`PENDING`); `decide` resumes it once | Section 4, Section 6.2 | `tests/test_dispatch.py` |
| A4 | A write that cannot be confirmed | `Status.UNKNOWN`: not reported as success and not retried | Section 6.2, Section 7 | `tests/test_dispatch.py` |
| A5 | A tampered pending operation | Changed persisted arguments never execute | Section 7 | `tests/test_dispatch.py` |
| A6 | Another tenant or a non-participant reading a conversation | `PermissionError` from `converse` | Section 7 | `tests/test_runtime.py` |
| A7 | Re-entrant model calls | A transport that calls the model again is refused | Section 7 | `tests/test_runtime.py` |

**Table A-2 — AI-specific challenges (probabilistic)**

| # | Challenge | Mechanism | Specified in | Proof |
|---|---|---|---|---|
| B1 | The model invents a tool or its arguments | Forged calls and arguments that fail the typed schema never run; the turn falls back | Section 5, Section 7 | `tests/test_runtime.py`, `tests/test_logical_capabilities.py` |
| B2 | The model reaches a write | Material capabilities are refused at construction; unauthorized reads are refused (`LogicalRead`, `RetrievalTool`) | Section 4, Section 5 | `tests/test_runtime.py` |
| B3 | Injection in tool results | Evidence that carries instructions ends the turn in its fallback, with no further model call | Section 7 | `tests/test_runtime.py`, `tests/test_logical_capabilities.py` |
| B4 | Runaway loops and cost | Limits on tokens, model calls, depth, seconds, tool calls and cost (`TurnBudget`, `Prices`); a delegated specialist shares the parent's ledger | Section 5, Section 6 | `tests/test_runtime.py`, `tests/test_logical_capabilities.py` |
| B5 | An unverified or refused answer | The application's evaluator decides; otherwise the response is degraded or the turn falls back | Section 6 | `tests/test_runtime.py` |
| B6 | Malformed structured output | `GovernedChatModel.with_structured_output` validates against the schema; a mismatch fails | Section 5 | `tests/test_runtime.py` |
| B7 | Sensitive data in follow-ups | Only history the caller marks visible is used, and it is redacted | Section 6.1, Section 7 | `tests/test_runtime.py` |

**Table A-3 — Where they meet: the model proposes, a governed workflow acts**

| # | Challenge | Mechanism | Specified in | Proof |
|---|---|---|---|---|
| C1 | A model proposal acting directly | `Dispatcher`: only a registered E2A workflow acts; a proposal whose operation does not match is refused; a rejection posts nothing; `REFUSED` is reported only when nothing was sent | Section 4, Section 6.2 | `tests/test_dispatch.py` |
| C2 | Approval by the wrong person, or of something else | A second authorized reviewer, the exact reviewed digest and fresh facts; the requester cannot approve | Section 6.2, Section 7 | `tests/test_dispatch.py` |
| C3 | Approval switched off | A `Dispatcher` without a governance engine cannot be built | Section 4 | `tests/test_dispatch.py` |

Evidence level: offline tests with simulated inference and local stores, as the evidence boundary at the top of this document states.
