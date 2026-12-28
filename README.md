# E2A orchestration

<!-- e2a-docs-link -->

**Documentation:** [Enterprise-to-Agentic (E2A) Framework: Guides and API Reference](https://subhamviky.github.io/e2a-docs/) · [Adaptive agents: guide and samples](https://subhamviky.github.io/e2a-docs/orchestration/) · [CQRS and adaptive agents manual (PDF)](https://github.com/subhamviky/e2a-docs/blob/main/pdf/E2A_CQRS_and_Adaptive_Agents_Manual.pdf)

<!-- /e2a-docs-link -->

**Related concrete-agent implementation reference:** [Business case, use cases, HLD/LLD, security, tests and evidence limits](https://github.com/subhamviky/e2a-managed-providers/blob/main/docs/design/CONCRETE_AGENTS_DESIGN.md). The concrete-agent examples show application-level specialist routing, model/tool loops and A2A/MCP integration seams; they do not imply the orchestration extension is exercised by every example.

**Design:** [business case, HLD, LLD, runtime sequence, trust boundaries and tests](docs/design/E2A_ORCHESTRATION_DESIGN.md) · [PDF](docs/design/E2A_Orchestration_Design.pdf)

Optional Python extension for [E2A v1.25.0](https://github.com/subhamviky/e2a-framework/tree/v1.25.0). The adaptive agent collects evidence. Only a separately registered E2A workflow can act on a proposal. This repository does not deploy a service. [The challenges it handles, at a glance](#challenges-handled-at-a-glance).

For a business-oriented walkthrough of how applications consume these contracts (AdaptiveEvidenceAgent, GovernedChatModel, RetrievalTool, LogicalRead, Dispatcher), see the [Agent Framework Studio](https://subhamviky.github.io/enterprise-agentic-showcase/framework-studio/) in the enterprise-agentic-showcase. It is read-only and does not run the frameworks.

<!-- design-docs-link -->

**Design documents:** [this repository's design documents, Markdown and PDF](#design-documents) · [every design document across the portfolio](https://github.com/subhamviky/subhamviky/blob/main/DESIGN_DOCUMENTS.md)

<!-- /design-docs-link -->

## Challenges handled at a glance

**E2A orchestration is E2A's extension for adaptive, read-only agent turns.** The model chooses which granted reads to make; E2A's budgets, identity and governance bound each turn; and only a registered E2A workflow, after approval, can act on what the model proposes. It inherits the core's controls ([E2A's table](https://github.com/subhamviky/e2a-framework#challenges-handled-at-a-glance)) and adds these. Each row links the tests that exercise it; the [design document, Appendix A](docs/design/E2A_ORCHESTRATION_DESIGN.md#appendix-a-challenges-handled-traceability) traces each row to its specification.

| # | Challenge | How it is handled | Proof |
|---|---|---|---|
| | **Distributed-system challenges (deterministic)** | | |
| A1 | Two turns on one conversation at once | `converse` appends with compare-and-append on the expected version; a competing turn gets `ConversationConflict` before any inference and can retry | [test_runtime](tests/test_runtime.py) |
| A2 | A cancelled turn holding capacity | Cancellation releases the admission permit and the budget reservation (`Turn.reserve`) | [test_runtime](tests/test_runtime.py) |
| A3 | A wait or crash between proposal and action | `Dispatcher.submit` pauses in E2A's checkpoint (`PENDING`); `decide` resumes it once | [test_dispatch](tests/test_dispatch.py) |
| A4 | A write that cannot be confirmed | `Status.UNKNOWN`: not reported as success and not retried | [test_dispatch](tests/test_dispatch.py) |
| A5 | A tampered pending operation | Changed persisted arguments never execute | [test_dispatch](tests/test_dispatch.py) |
| A6 | Another tenant or a non-participant reading a conversation | `PermissionError` from `converse` | [test_runtime](tests/test_runtime.py) |
| A7 | Re-entrant model calls | A transport that calls the model again is refused | [test_runtime](tests/test_runtime.py) |
| | **AI-specific challenges (probabilistic)** | | |
| B1 | The model invents a tool or its arguments | Forged calls and arguments that fail the typed schema never run; the turn falls back | [test_runtime](tests/test_runtime.py), [test_logical_capabilities](tests/test_logical_capabilities.py) |
| B2 | The model reaches a write | Material capabilities are refused at construction; unauthorized reads are refused (`LogicalRead`, `RetrievalTool`) | [test_runtime](tests/test_runtime.py) |
| B3 | Injection in tool results | Evidence that carries instructions ends the turn in its fallback, with no further model call | [test_runtime](tests/test_runtime.py), [test_logical_capabilities](tests/test_logical_capabilities.py) |
| B4 | Runaway loops and cost | Limits on tokens, model calls, depth, seconds, tool calls and cost (`TurnBudget`, `Prices`); a delegated specialist shares the parent's ledger | [test_runtime](tests/test_runtime.py), [test_logical_capabilities](tests/test_logical_capabilities.py) |
| B5 | An unverified or refused answer | The application's evaluator decides; otherwise the response is degraded or the turn falls back | [test_runtime](tests/test_runtime.py) |
| B6 | Malformed structured output | `GovernedChatModel.with_structured_output` validates against the schema; a mismatch fails | [test_runtime](tests/test_runtime.py) |
| B7 | Sensitive data in follow-ups | Only history the caller marks visible is used, and it is redacted | [test_runtime](tests/test_runtime.py) |
| | **Where they meet: the model proposes, a governed workflow acts** | | |
| C1 | A model proposal acting directly | `Dispatcher`: only a registered E2A workflow acts; a proposal whose operation does not match is refused; a rejection posts nothing; `REFUSED` is reported only when nothing was sent | [test_dispatch](tests/test_dispatch.py) |
| C2 | Approval by the wrong person, or of something else | A second authorized reviewer, the exact reviewed digest and fresh facts; the requester cannot approve | [test_dispatch](tests/test_dispatch.py) |
| C3 | Approval switched off | A `Dispatcher` without a governance engine cannot be built | [test_dispatch](tests/test_dispatch.py) |

Offline tests with simulated inference and local stores; see [Release scope](#release-scope).

## Install and verify

Use Python 3.12 and Git in a clean virtual environment.

```sh
python -m pip install '.[adaptive,test]'
python -m pip check
python -I -m pytest -q tests
python -m e2a.conformance --strict --quiet e2a_orchestration
```

The base install includes the dispatcher and conversation helper. The adaptive extra pins LangChain 1.7.0, langchain-core 1.9.5 and LangGraph 1.3.3. LangChain owns its internal graph. Treat a custom graph step as an on-demand extension when a consumer demonstrates a coordination or recovery requirement beyond the standard adaptive agent and governed workflow. Orchestration v0.5.4 pins the E2A v1.25.0 core source. Orchestration v0.5.3 pins v1.23.0. Orchestration v0.5.2 pins v1.22.0. Orchestration v0.5.0, v0.5.1 and v0.4.4 pin v1.20.2. Orchestration v0.4.1 remains the pin for E2A v1.18.0. Orchestration v0.4.0 remains the pin for E2A v1.17.0. Orchestration v0.3.2 remains available for hosts on E2A v1.16.1. Classifier-enabled hosts should follow the [v1.17.0 migration note](https://github.com/subhamviky/e2a-framework/blob/v1.17.0/docs/capability-declarations.md#migrate-classifier-routes-to-v1170). If using cloud adapters, use the adapters subdirectory at the same E2A tag. Managed providers v0.2.7 and orchestration v0.4.1 pin E2A v1.18.0 and were installed together in the provider Gemini extra job and the finance assistant. Managed providers v0.2.6 and orchestration v0.3.1 remain the pair for E2A v1.16.0. For the earlier verified combination, use orchestration v0.3.0 and managed providers v0.2.5 with E2A v1.15.0.

## Read-only integration

For a runnable offline example see [the scripted model and tool round trips](tests/test_runtime.py). Create one agent per turn. Share the trusted native E2A service and its admission controls across turns.

```python
from e2a_orchestration.adaptive.agents import AdaptiveEvidenceAgent
from e2a_orchestration.adaptive.middleware import Prices
from e2a_orchestration.tools.governed_tools import Read

def investigate(identity, services, policy, question):
    agent = AdaptiveEvidenceAgent(
        identity=identity, config=services,
        reads={"lookup": Read("Read one allowed record", policy.project)},
        authorize=policy.can_read, redact=policy.redact,
        evaluate=policy.verify_answer,
        prices=Prices(per_token=policy.max_micros_per_token),
    )
    return agent.investigate(question)["response"]["text"]
```

- Resolve identity and entitlements at ingress. Bind services, prices and policy in trusted application code. The model sees one string argument named `query`. Authorize each record using the identity, tool name and arguments. Apply tenant filters at the data source. Project and redact before returning any evidence. The retrieval adapter calls a synchronous E2A pipeline through a worker thread. A running synchronous read may finish after cancellation, so enforce backend timeouts too.
- The agent calls inherited `BaseAgent.run`. It plans in `_prepare` and by default reserves an additional model call for synthesis. [Prepared-answer reuse](#optional-prepared-answer-reuse) can skip that call while retaining evaluation. Require an application evaluator that checks citations and rejects unverified material claims even when no tool was selected. Do not expose raw diagnostic state, trajectories or prompts. Keep external tracing disabled unless independently approved and sanitized.
- Only unary text, canonical tool calls and standalone Pydantic JSON output are supported. Streaming is disabled and unsupported options fail closed. Transport retries, semantic caching and model fallback routes are disabled for the turn. Keep tool schemas and evidence small. Set `adaptive_*` limits through E2A. Model reservations use serialized input bytes, a configurable framing allowance and a hard output cap. Validate those ceilings with the provider tokenizer and rates before live use. Costs are conservative reservations in millionths of USD. Supply zero only for known free calls. Missing usage refuses the answer.
- Use `conversation.converse` with an authorized E2A store and current visibility predicate. It selects up to four messages, trims each to 512 characters and appends one redacted read-only exchange with compare-and-append. One turn at a time is admitted per tenant and conversation on the same store instance in a process. Competing local turns fail before inference. Separate store instances or processes can both consume inference before compare-and-append rejects the stale write. The local guard defaults to one store object. Hosts using multiple adapters for the same backend may pass the same trusted `store_namespace` to `converse`. Use a stable namespace that identifies the database and collection. Derive it from deployment configuration and assign a unique namespace to each logical backend. Unrelated stores sharing a namespace can block each other for matching tenant and conversation IDs within the same process. A deployment that needs to reject duplicate inference across workers requires a shared reservation before inference. Never replay an effect to repair history.

## Typed logical capability tools

Use a `LogicalRead` when a registered E2A capability owns implementation
selection. Add it to the agent's `reads` mapping under a model-safe tool name.
Supply explicit trusted grants and a projection that returns text from the
validated business output. Use the existing `Read` descriptor for legacy
one-string tools.

```python
from e2a_orchestration.tools.governed_tools import LogicalRead

reads = {
    "lookup": LogicalRead(
        registry, "finance.lookup", 1,
        granted_implementations=frozenset({"finance.specialist", "finance.direct"}),
        project=lambda body: body["summary"],
    ),
}
```

The model sees one schema per logical capability version. The core validates
the original JSON arguments and selects the authorized binding. Logical tool
names must be unique across the agent's registered reads and existing tool
configuration. The projection receives only the validated output body. The
model receives bounded redacted text and the logical capability version.
Implementation IDs, transport responses and internal execution details stay
inside trusted code. Capability results are untrusted evidence.

The adaptive loop uses the same request-scoped ledger for parent model
requests, logical reads and local specialists. The core owns accounting for
each logical dispatch and charges delegated specialist calls separately from
leaf I/O. The existing `adaptive_usage.reserved` field reports aggregate
reservations. `tokens` and `cost_ceiling_micros` describe the parent adaptive
model calls. To join an existing trusted request, pass both `ctx` and
`budget` to `investigate`. The effective deadline is the earlier one and the
read-only path clears any inherited effect key. The initial local specialist
seam supports deterministic or bounded E2A model specialists. Stateful adaptive
agents are used as the entry point for the evidence loop.

The `GovernedChatModel` facade uses async unary inference through an E2A
provider service on the bridge. It rejects `DelegatedRuntime`. Managed-agent
sessions and peer handoff are outside this read loop. The current RAG
integration is [RetrievalTool](e2a_orchestration/tools/retrieval.py), which
wraps the E2A pipeline behind scoped reads. A custom graph step is conditional
on a workload that needs explicit graph state or recovery beyond the existing
agent loop and BaseWorkflow.

Rollback by replacing the opt-in logical read descriptors with the previous
registered reads or by restoring the previously verified release pins together.

## Proposal and decision boundary

[Dispatcher tests](tests/test_dispatch.py) demonstrate a governed pause, approval, rejection and recovery. The caller must independently resolve a candidate operation and exact typed facts from authorized evidence. Never deserialize a model response directly into a trusted proposal. Bind only vetted workflows that use declared material steps, an enforced approval stage, stable claim keys and authoritative readback. The application must verify source versions, recheck live requester and approver permission, and condition the write on the revision at commit. A trusted host may set `Binding.future_skew_seconds` from 0 to 5 for observation timestamps at submission and approval. The default is zero. Evidence expiry and current-state checks still apply.

`Dispatcher.submit` supplies the canonical digest, source facts and business arguments to `BaseWorkflow.execute`. E2A owns the claim and checkpoint. For pending operations show the exact persisted operation to a second authorized person. Pass that reviewed digest and the verified decider to `Dispatcher.decide`. It verifies the checkpoint and resumes the original workflow. A successful write requires independent readback before reporting confirmation. Reconcile unknown results through the system of record. Never rerun planning or issue a new key for recovery. Production use requires trusted durable, tenant-isolated checkpoint and idempotency stores.

## Release scope

The offline acceptance tests use simulated inference and local stores. No live provider validation, price benchmark or financial deployment is claimed. Roll back by disabling the optional consumer path and restoring the prior verified dependencies. Retain claims, approvals and history.

Licensed under [Apache-2.0](LICENSE).

### Optional prepared answer reuse

Set `reuse_prepared_answer=True` when constructing a read-only
`AdaptiveEvidenceAgent` to evaluate the completed answer from governed
preparation using the E2A v1.14.0 lifecycle. The default still performs a
separate synthesis call. Reuse applies the same evidence evaluator, redaction,
deadline and fallback checks. The governed model adapter accounts for the
prepared answer as it runs.

Offline fixtures with zero, one and two reads produced the same verified answer
with 2 to 1, 3 to 2 and 4 to 3 model calls respectively. The paired tests check
usage, scoped reads and evidence redaction. Separate tests check empty,
unverified and refused results. These scripted fixtures do not establish
production quality, cost or latency.

### Offline evidence budget check

The scripted invoice and settlement fixture in [runtime tests](tests/test_runtime.py)
passes with two reads and four model calls. A third read leaves no call for final
synthesis at the same four-call limit, so the turn returns the evaluated fallback.
The fixture raises the token allowance to isolate the call limit. It checks evidence
delivery and bounded behavior with scripted replies. Live answer quality, latency
and cost require a separate evaluation. Use the existing budget settings when an
application has verified that a larger allowance is justified.

For a live evaluation of the four-call boundary, use the existing native
Gemini provider with the same compatible core pin as orchestration. Obtain
approval for paid calls and use synthetic invoice, settlement and ledger
records with known answers. Include one two-read question, one three-read
question, and one case with missing evidence. Run the same questions at the
default and candidate limits. Record model and provider versions, exact
grounded facts, unsupported claims, fallback status, model calls, token usage,
latency and estimated cost. Publish results beside this fixture before
changing defaults. Live measurements remain pending.

## Ownership of conversation state and delegated work

The conversation adapter persists authorized dialogue and retention metadata.
The application owns authoritative records, specification versions and tool
grants. The governed workflow owns claims, approval and checkpoint state. A
conversation reference to a run or proposed action is navigation context.

The optional agent runs a bounded LangChain evidence loop using the native
E2A inference lifecycle. LangGraph is part of the standard agent internals.
Locally delegated specialists share trusted identity and a turn ledger.
REST and MCP can carry governed tool reads. Remote specialist transport,
peer hand-off and A2A protocol interoperability remain deferred.

[Core capability and migration contracts](https://github.com/subhamviky/e2a-framework/blob/v1.17.0/docs/capability-declarations.md)

<!-- design-docs:begin -->
## Design documents

Each design document is Markdown here, with a PDF copy to view or download where one exists.

| Document | Read | PDF |
|---|---|---|
| E2A orchestration design | [Markdown](docs/design/E2A_ORCHESTRATION_DESIGN.md) | [View](docs/design/E2A_Orchestration_Design.pdf) · [Download](https://github.com/subhamviky/e2a-orchestration/raw/main/docs/design/E2A_Orchestration_Design.pdf) |

Every design document across the portfolio, in one table: [design document index](https://github.com/subhamviky/subhamviky/blob/main/DESIGN_DOCUMENTS.md).
<!-- design-docs:end -->
