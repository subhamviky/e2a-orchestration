# Changelog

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
