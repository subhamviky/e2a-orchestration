# Agent guide: e2a-orchestration

For coding agents and new contributors. This file is a map. It links to the authoritative documents and does not repeat them.

## What this repository is
E2A's extension for adaptive, read-only agent turns. The model chooses which granted reads to make; only a registered E2A workflow, after approval, acts on a proposal. The package is `e2a_orchestration/`.

## Where the truth lives
| Question | Authoritative document |
|---|---|
| What must it do, and how is it designed? | [Design](docs/design/E2A_ORCHESTRATION_DESIGN.md), [README](README.md) |
| How is code written? | The [coding standard](https://github.com/subhamviky/e2a-framework/blob/main/docs/coding-standard.md) |

If documents disagree, say so in your change and fix the documentation; do not pick silently.

## How code is written here
Full standard: [coding standard](https://github.com/subhamviky/e2a-framework/blob/main/docs/coding-standard.md).

State
- Pass request data through parameters: `ctx` (read-only) and a typed state. Never store it on `self`.
- `self` holds only what belongs to the class for its whole life: clients, stores, limits, settings, locks.
- Return one result. If a method handles several items, return `data`, `failed_keys` and `messages`.
- At most five parameters besides `self` and `ctx`. Above that, use a typed state or a frozen dataclass.
- Never rename an E2A hook parameter, a state field, or a stored or public name.

Names
- keys: `order_keys` | table: `order_list` | table by key: `orders_by_key`
- structure: `order_state` or `order` | changed by the method: `order_draft` | context: `ctx`
- output: `result.data`, `result.failed_keys`, `result.messages`
- local: `total_amount` | class-wide: `self._limits` | constant: `MAX_ITEMS`
- No single letters or generic names such as `data`, `raw` or `item` for parameters.

Working order
1. Read the requirement or design. If behaviour changes, change that text first and get it agreed.
2. Write the code and the test.
3. Update the README, design documents and changelog.
4. Run the verify commands below.

Existing code: apply this to what you add or change. Do not rename other code on the way.

## Verify before you finish
```bash
pip install '.[adaptive,test]'
pip check
python -m e2a.conformance --strict --quiet e2a_orchestration
python -I -m pytest -q tests
```

## Rules for changes
- The model never reaches a write: material capabilities are refused at construction. Do not relax this.
- `import e2a_orchestration` must not import LangChain ([CI](.github/workflows/ci.yml) checks it).
- Reuse E2A for claims, checkpoints, identity and budgets. Do not re-implement them.
- Never weaken a test or a limit to make it pass. A person creates tags and releases.
