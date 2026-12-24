"""Business effects stay outside the graph. Only a trusted binding can delegate."""
from dataclasses import asdict, dataclass
from enum import Enum
from types import MappingProxyType
from typing import Callable, Mapping

from e2a import (ApprovalStage, BaseGovernanceFramework, ArgumentSource, BaseCheckpointStore, BaseIdempotencyStore,
                 BaseWorkflow, Identity, SourceKind, operation_digest, verify_approval)


class Status(str, Enum):
    """What happened to the business change.

    CONFIRMED  the application's readback found it in the system of record
    PENDING    a second person has to decide
    REFUSED    nothing was sent: a rejection, or a refusal before the change
    UNKNOWN    look in the system of record before you start a new request
    """
    CONFIRMED = "confirmed"
    PENDING = "pending"
    REFUSED = "refused"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Outcome:
    status: Status
    checkpoint_id: str | None = None


@dataclass(frozen=True)
class Proposal:
    operation: str
    revision: str
    facts: Mapping[str, ArgumentSource]

    def __post_init__(self):
        object.__setattr__(self, "facts", MappingProxyType(dict(self.facts)))


@dataclass(frozen=True)
class Binding:
    workflow: BaseWorkflow
    schema: Mapping[str, type]
    authorize: Callable
    current: Callable
    effect_key: Callable
    readback: Callable
    max_age: float
    future_skew_seconds: float = 0


class Dispatcher:
    """One application-owned registry. Authorizers must consult live entitlements."""
    def __init__(self, registry, config):
        self.registry = MappingProxyType(dict(registry))
        self.config = dict(config)
        governance = config.get("governance_engine")
        if not isinstance(governance, BaseGovernanceFramework) or not any(
                isinstance(stage, ApprovalStage) for stage in governance.stages):
            raise ValueError("approval governance required")
        if not isinstance(config.get("checkpoint_store"), BaseCheckpointStore) or not isinstance(
                config.get("idempotency_store"), BaseIdempotencyStore):
            raise ValueError("workflow claim and approval stores required")
        if not all(isinstance(b.workflow, BaseWorkflow) for b in registry.values()):
            raise ValueError("only governed workflows may be registered")

    def _validate(self, who, proposal, digest):
        op = proposal.operation
        binding = self.registry.get(op)
        if not binding or binding.authorize(who, "request", proposal) is not True:
            raise PermissionError("unregistered or denied operation")
        if proposal.facts.keys() != binding.schema.keys() or any(
                type(f.value) is not binding.schema[k] for k, f in proposal.facts.items()):
            raise ValueError("operation schema mismatch")
        values = verify_approval(digest, who, op, proposal.revision, proposal.facts,
                                 max_age=binding.max_age, current=binding.current,
                                 future_skew_seconds=binding.future_skew_seconds)
        return binding, values

    @staticmethod
    def _result(result, binding, who, proposal):
        if result.get("status") == "AWAITING_WEBHOOK" and result.get("checkpoint_id"):
            return Outcome(Status.PENDING, result["checkpoint_id"])
        # The change comes before the way the workflow ended: a later step may be refused or fail, and may
        # overwrite the outcome with its own. So the system of record is asked whenever something was sent.
        outcome = result.get("outcome")
        if outcome is None and result.get("status") != "CONFLICT" and (
                result.get("status") == "REJECTED" or result.get("refusal")):
            return Outcome(Status.REFUSED)
        if outcome in {"COMMITTED", "NOT_COMMITTED"}:
            try:
                if binding.readback(who, proposal, result) is True:
                    return Outcome(Status.CONFIRMED)
            except Exception:
                pass  # Lost confirmation is ambiguous. Never repeat the effect here.
        # Also a CONFLICT: the key was used before, with other content or with facts read at another time.
        return Outcome(Status.UNKNOWN)

    def submit(self, requester: Identity, proposal: Proposal):
        digest = operation_digest(requester, proposal.operation, proposal.revision, proposal.facts)
        binding, values = self._validate(requester, proposal, digest)
        key = binding.effect_key(requester, proposal)
        if type(key) is not str or not key.strip():
            raise ValueError("stable domain key required")
        state = dict(tenant_id=requester.tenant_id, user_id=requester.subject,
                     operation=proposal.operation, revision=proposal.revision,
                     arguments=values, proposal_digest=digest, requires_human_approval=True,
                     sources={k: asdict(v) for k, v in proposal.facts.items()})
        result = binding.workflow.execute(state, self.config, idempotency_key=key)
        return self._result(result, binding, requester, proposal)

    def decide(self, actor: Identity, checkpoint_id: str, *, approve: bool, reviewed_digest: str):
        if type(approve) is not bool or not actor.subject or not actor.tenant_id:
            raise PermissionError("verified decision required")
        saved = self.config["checkpoint_store"].load(checkpoint_id, self.config, tenant_id=actor.tenant_id)
        if (not saved or saved["status"] != "PENDING" or saved["tenant_id"] != actor.tenant_id
                or saved["requested_by"] == actor.subject or not saved.get("step")):
            raise PermissionError("unavailable or unauthorized checkpoint")
        state = saved["state"]
        who = Identity(actor.tenant_id, saved["requested_by"])
        facts = {k: ArgumentSource(**{**v, "kind": SourceKind(v["kind"])}) for k, v in state["sources"].items()}
        proposal = Proposal(state["operation"], state["revision"], facts)
        binding = self.registry.get(proposal.operation)
        if (not binding or binding.authorize(actor, "decide", proposal) is not True
                or operation_digest(who, proposal.operation, proposal.revision, facts) != reviewed_digest
                or state["proposal_digest"] != reviewed_digest or state["tenant_id"] != actor.tenant_id
                or state["user_id"] != who.subject or saved["idempotency_key"] != binding.effect_key(who, proposal)):
            raise PermissionError("decision does not match the checkpoint")
        if approve:
            binding, values = self._validate(who, proposal, reviewed_digest)
            if values != state["arguments"] or any(type(state["arguments"][k]) is not type(v)
                                                   for k, v in values.items()):
                raise PermissionError("changed arguments")
        result = binding.workflow.resume(checkpoint_id, {"approved": approve, "decided_by": actor.subject},
                                         self.config, tenant_id=actor.tenant_id)
        return self._result(result, binding, who, proposal)
