"""Read-only turns use the caller's E2A history. No graph checkpoint store."""
from dataclasses import dataclass
from threading import Lock

from e2a import ConversationMessage, ConversationConflict


_ACTIVE_TURNS = set()
_ADMISSION_LOCK = Lock()


@dataclass(frozen=True)
class Answer:
    text: str
    version: int
    verified: bool


def converse(store, conversation_id, expected_version, turn_id, question, agent, *, visible, store_namespace=None):
    """Use one CAS append per read-only turn. Reject races instead of overwriting."""
    who = agent.identity
    store.load(who, conversation_id)  # Authorize before exposing admission state.
    if store_namespace is not None and (type(store_namespace) is not str or not store_namespace.strip()):
        raise ValueError("store_namespace must be a non-empty host-configured string")
    store_key = id(store) if store_namespace is None else store_namespace
    key = (store_key, who.tenant_id, conversation_id)
    with _ADMISSION_LOCK:
        if key in _ACTIVE_TURNS:
            raise ConversationConflict("conversation already has an active turn")
        _ACTIVE_TURNS.add(key)
    try:
        return _run_turn(store, conversation_id, expected_version, turn_id, question, agent, visible)
    finally:
        with _ADMISSION_LOCK:
            _ACTIVE_TURNS.remove(key)


def _run_turn(store, conversation_id, expected_version, turn_id, question, agent, visible):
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
