# Changelog

## v0.6.3

- **Pin E2A v1.30.0.** No code change here. E2A v1.30.0 removes the deprecated `messages` alias of the hook output log; hooks must declare `agent_log` ([E2A changelog](https://github.com/subhamviky/e2a-framework/blob/v1.30.0/CHANGELOG.md)).
- `AGENTS.md` and `CLAUDE.md` tell a coding agent or a new contributor where the truth lives, how code is written (the E2A coding standard) and what to run before finishing. No code change.

## v0.6.2

- **Pin E2A v1.29.0.** No code change here. In your own agents, rename the hook parameter `messages` (the run's output log) to `agent_log`. The old name works until E2A's next minor release and raises a `DeprecationWarning`. The prompt keeps its name. Read the [E2A changelog](https://github.com/subhamviky/e2a-framework/blob/v1.29.0/CHANGELOG.md).

## v0.6.1

- **Pin E2A v1.28.0.** No code change here, but the new Core changes behaviour. In your own workflows, note these points:
  - personal data is masked in a model's parsed output too (`structured_output`); an answer that breaks its schema through this is not valid;
  - a call answered through `model_routes` is counted once, with the price of the model that answered;
  - the managed guardrail stage sends every text of a request to the classifier; name exceptions with `guardrail_trusted_fields`;
  - a gateway tool inside a workflow can use the signed-in user's token, inside `gateway_user()`.

  Read "To upgrade" in the [E2A changelog](https://github.com/subhamviky/e2a-framework/blob/v1.28.0/CHANGELOG.md). It installs together with managed providers v0.7.0 and A2C v1.21.0.

## v0.6.0

- **A turn is reserved in the store. Behaviour change.** `converse()` uses `run_turn()` of E2A v1.27.0. Before, two processes could both call the model for one conversation, and only the second write failed. Now the second turn gets `ConversationConflict` before any inference.
- **Pin E2A v1.27.0.** v1.26.0 refuses an agent that calls a model after its approval and then posts (`MODEL_AFTER_APPROVAL`).

**To upgrade:**

1. Pass `Answer.version` with the next turn, also after an unverified answer. The version now goes up by 2 for each turn. After an exception, load the history again.
2. Use a new `turn_id` after an unverified answer or an exception. The old one is closed.
3. A process that stops leaves its turn open. Call `e2a.abandon_turn()` when you know that it no longer runs.
4. With Firestore, use `e2a-adapters` 1.17.0 from the same E2A tag on every instance. A conversation now holds 64 turns, not 128.
5. `store_namespace` has no effect. You can remove it.

Stored conversations of earlier releases stay readable.

## v0.5.4

- **Pin E2A v1.25.0.** No code change here, but Core v1.24.0 and v1.25.0 change behaviour. In your own workflows, note these points:
  - the firewall searches every text field for injected instructions; name exceptions with `trusted_fields`;
  - an agent with a model step needs `_evaluate_output` and `_fallback`;
  - `retrieve()` refuses an unknown argument, and a filter that the index does not support;
  - with a bound reranker, the search fetches 20 passages first (`rag_candidates`).

  Read "To upgrade" in the [E2A changelog](https://github.com/subhamviky/e2a-framework/blob/v1.25.0/CHANGELOG.md). It installs together with managed providers v0.6.0 and A2C v1.20.0.

## v0.5.3

- **Pin E2A v1.23.0.** No code change here, but the new Core changes behaviour. In your own workflows, note these points:
  - a material tool is sent once; set `honours_idempotency_key = True` on a tool whose target recognises a repeated key, and it is retried as before;
  - the same request, sent again while it waits for approval, keeps its one approval task;
  - retrieval without an `embedding_model` is an error, unless the index searches by keyword.

  Read "To upgrade" in the [E2A changelog](https://github.com/subhamviky/e2a-framework/blob/v1.23.0/CHANGELOG.md). It installs together with managed providers v0.5.0 and A2C v1.19.0.

## v0.5.2

- **Pin E2A v1.22.0.** No code change here, but the new Core changes behaviour. The dispatcher already names the requester of a change. In your own workflows, note these points:
  - a request that can need an approval must name its requester (`requested_by` or `user_id`);
  - one approval covers one posting step;
  - with a `tool_policy`, an agent that it does not name gets no tool.

  Read "To upgrade" in the [E2A changelog](https://github.com/subhamviky/e2a-framework/blob/v1.22.0/CHANGELOG.md). It installs together with managed providers v0.4.1 and A2C v1.17.0.

## v0.5.1

- **The adaptive agent returns what a provider needs back with a tool result (ORC-004).** Managed providers v0.4.0 puts Gemini's thought signatures, Claude's thinking blocks and OpenAI's reasoning items on a tool call as `provider_data`. The agent kept only the id, name and arguments, so a Gemini 3 model refused the turn after the first read. The data counts toward the token limit of the turn: if a turn now ends in the fallback, raise `adaptive_tokens`.

## v0.5.0

The E2A pin stays v1.20.2. E2A v1.21.0 changes only the Java library.

- **The dispatcher reports what happened to the change, not how the workflow ended (ORC-001, #25). Behaviour change.** When a posting went through and a later step was refused, the caller got `REFUSED`, and a user could reasonably start a new request. Now:
  - when something was sent, the application's `readback` decides: `CONFIRMED` if it finds the change, else `UNKNOWN`. This also holds when a later step was refused, failed or reported its own outcome;
  - `REFUSED` means that nothing was sent: a rejection, or a refusal before the change;
  - asking again for the same change with facts that were read again gives `UNKNOWN`, no longer `REFUSED`.
- **Several reads in one reply wait for their turn (ORC-002, #26).** With the default `adaptive_concurrency` of 1, the second read was refused and the whole turn fell back. The limits on calls, tokens, cost and time still count every read.
- **An input field that LangChain would replace is refused when the agent is built (ORC-003, #27). Behaviour change.** The value of a field named `config`, `run_manager` or `self` never reached the read. Rename such a field in the capability's input schema.

**Check your code** where it handles `Status.REFUSED` and `Status.UNKNOWN`: for `UNKNOWN`, look in the system of record before you start a new request.

## v0.4.4

- Pin released E2A v1.20.2, which recognises its own write after a lost database answer. No orchestration code change.
- Links to the [documentation website](https://subhamviky.github.io/e2a-docs/) in the README and the design document.

## v0.4.3

- Pin released E2A v1.20.1, which closes two cases of a repeated posting: a step that fails after its own posting, and a repeat while a workflow waits for an approval. No orchestration code change. v0.4.2 remains the pin for E2A v1.20.0.

## v0.4.2

- Pin released E2A v1.20.0, the version the whole family now shares. No orchestration behavior change. v0.4.1 remains the pin for E2A v1.18.0.

## v0.4.1

- Pin released E2A v1.18.0. No orchestration behavior change. v0.4.0 remains the pin for E2A v1.17.0.

## v0.4.0

- Pin released E2A v1.17.0. Classifier-enabled routers now require a positive confidence floor on every binding. See the [migration note](https://github.com/subhamviky/e2a-framework/blob/v1.17.0/docs/capability-declarations.md#migrate-classifier-routes-to-v1170).
- Let trusted hosts share local turn admission across store wrappers via a stable namespace.
- Check compatibility with E2A main in CI alongside the released dependency set.

## v0.3.2

- Pin released E2A v1.16.1 and expose its opt-in future observation tolerance per trusted workflow binding.

- Reject competing local conversation turns before inference and release admission on every exit.

## v0.3.1

- Pin released E2A v1.16.0 and verify standalone and adaptive installs.
- Include delegation-scope diagnostics and runtime boundary documentation.

## v0.3.0

- Expose typed logical capability reads backed by E2A v1.15.0.
- Share the turn ledger across adaptive inference, logical reads and local specialists.
- Support an inherited trusted context and ledger with the earlier deadline.
- Keep legacy query tools and the independent workflow dispatcher.

## v0.2.0

- Support opt-in evaluation of prepared answers through E2A v1.14.0.

## v0.1.0

- Optional LangChain agent using E2A v1.12.0 for inference and governed reads.
- Versioned conversation integration and a separate deterministic workflow dispatcher.
- Offline tests with scripted responses and in-memory stores.
