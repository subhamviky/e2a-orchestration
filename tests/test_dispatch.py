from dataclasses import replace
import time

import pytest
from e2a import (ApprovalStage, ArgumentSource, BaseAgent, BaseGovernanceFramework, GovernanceRefusal,
                 BaseWorkflow, Identity, SourceKind, Step, Steps, operation_digest)
from e2a_inmemory_adapters import InMemoryCheckpointStore, InMemoryIdempotencyStore

from e2a_orchestration.dispatch import Binding, Dispatcher, Proposal, Status

OWNER = Identity("a", "author")
REVIEWER = Identity("a", "reviewer")


class Governance(BaseGovernanceFramework):
    stages = [ApprovalStage()]


class Post:
    material = True

    def __init__(self):
        self.calls = []

    async def execute(self, payload, config, ctx, idempotency_key):
        self.calls.append((ctx.tenant_id, idempotency_key, payload))
        return {"physical_success": True, "status": "OK"}


class Writer(BaseAgent):
    def _build_messages(self, state, ctx):
        return None

    def _act(self, state, ctx, io_modify):
        return [io_modify.call("post", state["arguments"])]


class Flow(BaseWorkflow):

    def _build_workflow(self, ctx):
        return Steps(Step("post", Writer(), material=True))

    def _generate_idempotency_key(self, state, ctx):
        raise AssertionError("must retain original key")

    def _handle_error(self, error, state, ctx):
        raise error


@pytest.fixture
def case():
    post = Post()
    cfg = dict(tools={"post": post}, governance_engine=Governance(),
               checkpoint_store=InMemoryCheckpointStore(), idempotency_store=InMemoryIdempotencyStore())
    flags = {"fresh": True, "confirmed": True}
    binding = Binding(Flow(), {"amount": int},
                      lambda who, action, p: who == (OWNER if action == "request" else REVIEWER),
                      lambda *a: flags["fresh"], lambda *_: "stable-key",
                      lambda *_: flags["confirmed"], 30)
    proposal = Proposal("adjust", "v1", {
        "amount": ArgumentSource(SourceKind.READ, "ledger", "a", time.time(), "v1", 42)})
    digest = operation_digest(OWNER, "adjust", "v1", proposal.facts)
    return Dispatcher({"adjust": binding}, cfg), proposal, digest, post, flags


def test_pause_resume_once(case):
    d, p, digest, post, flags = case
    result = d.submit(OWNER, p)
    assert result.status == Status.PENDING and not post.calls
    checkpoint = result.checkpoint_id
    for user in (OWNER, Identity("b", "reviewer"), Identity("a", "other")):
        with pytest.raises(PermissionError):
            d.decide(user, checkpoint, approve=True, reviewed_digest=digest)
    with pytest.raises(PermissionError):
        d.decide(REVIEWER, checkpoint, approve=True, reviewed_digest="forged")
    flags["fresh"] = False
    with pytest.raises(PermissionError):
        d.decide(REVIEWER, checkpoint, approve=True, reviewed_digest=digest)
    assert not post.calls
    flags["fresh"] = True
    assert d.decide(REVIEWER, checkpoint, approve=True, reviewed_digest=digest).status == Status.CONFIRMED
    with pytest.raises(PermissionError):
        d.decide(REVIEWER, checkpoint, approve=True, reviewed_digest=digest)
    d.submit(OWNER, p)
    assert post.calls == [("a", "stable-key", {"amount": 42})]


def test_forged_proposal_and_rejection(case):
    d, p, digest, post, flags = case
    with pytest.raises(PermissionError):
        d.submit(OWNER, replace(p, operation="other"))
    result = d.submit(OWNER, p)
    assert d.decide(REVIEWER, result.checkpoint_id, approve=False, reviewed_digest=digest).status == Status.REFUSED
    assert not post.calls


def test_unverified_write_is_unknown(case):
    d, p, digest, post, flags = case
    flags["confirmed"] = False
    cp = d.submit(OWNER, p).checkpoint_id
    assert d.decide(REVIEWER, cp, approve=True, reviewed_digest=digest).status == Status.UNKNOWN
    assert len(post.calls) == 1


def test_changed_checkpoint_never_executes(case):
    dispatcher, p, digest, post, _ = case
    cid = dispatcher.submit(OWNER, p).checkpoint_id
    store = dispatcher.config["checkpoint_store"]
    checkpoint = store.load(cid, tenant_id="a")
    checkpoint["state"]["arguments"]["amount"] = 99
    store.save(checkpoint)
    with pytest.raises(PermissionError):
        dispatcher.decide(REVIEWER, cid, approve=True, reviewed_digest=digest)
    assert not post.calls


def test_approval_governance_is_mandatory(case):
    dispatcher, *_ = case
    with pytest.raises(ValueError):
        Dispatcher(dispatcher.registry, dict(dispatcher.config, governance_engine=None))


def test_trusted_clock_skew_applies_to_submit_and_approval(case, monkeypatch):
    from types import SimpleNamespace
    import e2a.provenance

    dispatcher, proposal, _, post, flags = case
    now = proposal.facts["amount"].observed_at
    monkeypatch.setattr(e2a.provenance, "time", SimpleNamespace(time=lambda: now))
    proposal = replace(proposal, facts={"amount": replace(proposal.facts["amount"], observed_at=now + 2)})
    digest = operation_digest(OWNER, proposal.operation, proposal.revision, proposal.facts)
    with pytest.raises(PermissionError, match="future observation"):
        dispatcher.submit(OWNER, proposal)

    binding = replace(dispatcher.registry["adjust"], future_skew_seconds=2)
    tolerant = Dispatcher({"adjust": binding}, dispatcher.config)
    pending = tolerant.submit(OWNER, proposal)
    assert pending.status == Status.PENDING
    flags["fresh"] = False
    with pytest.raises(PermissionError, match="unauthorized evidence"):
        tolerant.decide(REVIEWER, pending.checkpoint_id, approve=True, reviewed_digest=digest)
    flags["fresh"] = True
    assert tolerant.decide(REVIEWER, pending.checkpoint_id, approve=True, reviewed_digest=digest).status == Status.CONFIRMED


# ---- ORC-001: the caller learns what happened to the posting, not how the workflow ended

class Notify(BaseAgent):
    """The step after the posting; it does what the test asks for."""
    mode = "refuse"

    def _build_messages(self, state, ctx):
        return None

    def _act(self, state, ctx, io_modify):
        if self.mode == "refuse":
            raise GovernanceRefusal("QUOTA", "notification", "the quota is used up", retryable=True)
        if self.mode == "fail":
            raise RuntimeError("mail server down")
        return [io_modify.call("mail", {})]


class PostThenNotify(Flow):
    def _build_workflow(self, ctx):
        return Steps(Step("post", Writer(), material=True), Step("notify", Notify()))

    def _handle_error(self, error, state, ctx):
        state["error"] = str(error)


class Refusing(Writer):
    def _act(self, state, ctx, io_modify):
        raise GovernanceRefusal("CAPACITY", "capacity", "busy", retryable=True)


class RefuseBeforePosting(PostThenNotify):
    def _build_workflow(self, ctx):
        return Steps(Step("post", Refusing(), material=True))


class LostAnswer(Post):
    async def execute(self, payload, config, ctx, idempotency_key):
        self.calls.append((ctx.tenant_id, idempotency_key, payload))
        return {"physical_success": False, "outcome": "UNKNOWN", "status": "UNKNOWN"}


class MailRefused(Post):
    async def execute(self, payload, config, ctx, idempotency_key):
        return {"physical_success": False, "outcome": "NOT_COMMITTED"}


def approved(case, flow, post=None, **tools):
    d, p, digest, original, flags = case
    post = post or original
    d = Dispatcher({"adjust": replace(d.registry["adjust"], workflow=flow)},
                   dict(d.config, tools=dict(post=post, **tools)))
    cp = d.submit(OWNER, p).checkpoint_id
    return d, d.decide(REVIEWER, cp, approve=True, reviewed_digest=digest).status, post


@pytest.mark.parametrize("mode", ["refuse", "fail", "mail"])
def test_a_later_step_does_not_hide_the_posting(case, monkeypatch, mode):
    monkeypatch.setattr(Notify, "mode", mode)
    _, status, post = approved(case, PostThenNotify(), mail=MailRefused())
    assert status == Status.CONFIRMED and len(post.calls) == 1


def test_a_posting_that_the_ledger_does_not_show_stays_unknown(case):
    case[4]["confirmed"] = False
    assert approved(case, PostThenNotify())[1] == Status.UNKNOWN


def test_an_unknown_posting_is_never_reported_as_refused(case):
    assert approved(case, PostThenNotify(), LostAnswer())[1] == Status.UNKNOWN


def test_a_refusal_before_the_posting_stays_refused(case):
    _, status, post = approved(case, RefuseBeforePosting())
    assert status == Status.REFUSED and not post.calls


@pytest.mark.parametrize("post", [Post, LostAnswer])
def test_asking_again_with_facts_read_again_is_not_refused(case, post):
    d, _, post = approved(case, Flow(), post())
    again = replace(case[1], facts={"amount": replace(case[1].facts["amount"], observed_at=time.time())})
    assert d.submit(OWNER, again).status == Status.UNKNOWN
    assert len(post.calls) == 1
