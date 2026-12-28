"""Read-only turns use the caller's E2A history. No graph checkpoint store."""
from dataclasses import dataclass

from e2a import ConversationConflict, TurnAnswer, open_turn, run_turn


@dataclass(frozen=True)
class Answer:
    """The answer of one turn, and the version to pass with the next one."""
    text: str
    version: int
    verified: bool


def converse(store, conversation_id, expected_version, turn_id, question, agent, *, visible, store_namespace=None):
    """Run one read-only turn. The turn is reserved in the store before any inference, so a competing turn is
    refused on every instance that shares the store (e2a.run_turn). ConversationConflict: another turn is open, the
    version is stale, or this turn_id was used. Load the history again for its version.

    An unverified answer closes the turn without its dialogue. An exception closes it as FAILED. A process that
    stops leaves it open: free the conversation with e2a.abandon_turn(). Use a new turn_id after each of these.
    store_namespace is accepted for earlier callers and has no effect."""
    who = agent.identity
    history = store.load(who, conversation_id)
    if open_turn(history) is not None:
        raise ConversationConflict("conversation already has an active turn")
    if history.version != expected_version:
        raise ConversationConflict("stale turn")
    entries = [m for m in history.messages if (m.text or m.turn) and visible(who, m) is True]
    history_text = [_dialogue(m)[:512] for m in entries[-4:]]
    result = {}

    def work(_, key):
        result.update(agent.investigate(question, history=history_text))
        verified = result.get("evaluation") == "ACCEPTED" and not result.get("failure")
        # what is stored is bounded; the caller gets the whole answer
        return TurnAnswer(result["response"]["text"][:1024] if verified else "", remember=verified)

    # the work above has the full question; this one is only what the store keeps
    kept = agent.redact(question)[:1024]
    done = run_turn(store, who, conversation_id, turn_id, kept if kept.strip() else "[redacted]", work,
                    expected_version=expected_version)
    if done.status != "DONE":
        raise ConversationConflict("repeated ID")
    if not done.answer.remember:
        return Answer("Unable to verify this request.", done.version, False)
    return Answer(result["response"]["text"], done.version, True)


def _dialogue(entry):
    """Question and answer as one text. Entries before v0.6.0 hold them so."""
    if not entry.turn:
        return entry.text
    return "\n".join(m["content"] for m in entry.turn if m["role"] in ("user", "assistant") and m["content"])
