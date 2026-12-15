"""Read-only turns use the caller's E2A history. No graph checkpoint store."""
from dataclasses import dataclass

from e2a import ConversationMessage, ConversationConflict


@dataclass(frozen=True)
class Answer:
    text: str
    version: int
    verified: bool


def converse(store, conversation_id, expected_version, turn_id, question, agent, *, visible):
    """Use one CAS append per read-only turn. Reject races instead of overwriting."""
    who = agent.identity
    history = store.load(who, conversation_id)
    if (history.version != expected_version or not turn_id
            or any(m.message_id == turn_id for m in history.messages)):
        raise ConversationConflict("stale turn or repeated ID")
    history_text = [m.text[:512] for m in history.messages[-4:] if visible(who, m) is True]
    result = agent.investigate(question, history=history_text)
    text = result["response"]["text"]
    if result.get("evaluation") != "ACCEPTED" or result.get("failure"):
        return Answer("Unable to verify this request.", history.version, False)
    entry = ConversationMessage(turn_id, agent.redact(question)[:1024] + "\n" + text[:1024])
    updated = store.compare_and_append(who, conversation_id, expected_version, entry)
    return Answer(text, updated.version, True)
