"""A single turn owns its accounting, including the evaluated synthesis."""
from contextlib import contextmanager
from dataclasses import dataclass
import asyncio
import json
import math

from e2a import BudgetExceeded, TurnBudget


@dataclass(frozen=True)
class Prices:
    # Conservative ceiling per token, in millionths of USD. Zero is for simulation.
    per_token: int
    output_tokens: int = 256
    framing_tokens: int = 128

    def __post_init__(self):
        for value in (self.per_token, self.output_tokens, self.framing_tokens):
            if type(value) is not int or value < 0:
                raise ValueError("invalid price or limit")
        if not self.output_tokens or not self.framing_tokens:
            raise ValueError("positive framing and output limits required")


class Turn:
    def __init__(self, ctx, prices: Prices, *, budget=None):
        if budget is not None and not isinstance(budget, TurnBudget):
            raise TypeError("expected a trusted E2A turn budget")
        self.prices = prices
        self.budget = budget if budget is not None else TurnBudget(dict(ctx.settings), deadline=ctx.deadline)
        deadline = self.budget.deadline
        if ctx.deadline is not None and ctx.deadline.remaining() < deadline.remaining():
            deadline = ctx.deadline
        self.ctx = ctx.child(deadline=deadline, idempotency_key=None)
        self.depth = 0
        self.tokens = 0
        self.cost = 0
        self.seen = set()
        self.failed = False
        self.evidence = []
        # Reads that the model asks for in one reply wait here; the budget would refuse the ones over its limit.
        self.slots = asyncio.Semaphore(self.budget.limits["concurrency"])

    @contextmanager
    def reserve(self, messages, tools):
        self.ctx.deadline.check()
        self.depth += 1
        bound = len(json.dumps([messages, tools], ensure_ascii=False).encode())
        self.bound = bound + self.prices.framing_tokens + self.prices.output_tokens
        with self.budget.reserve("model", depth=self.depth, tokens=self.bound,
                                 cost_micros=self.bound * self.prices.per_token):
            yield self.ctx.deadline

    def account(self, result):
        self.ctx.deadline.check()
        if result.get("status") != "SUCCESS" or not result.get("physical_success") or result.get("truncated"):
            raise PermissionError("inference failed, refused or truncated")
        usage = result.get("usage") or {}
        counts = [usage.get(k) for k in ("input_tokens", "output_tokens")]
        if any(type(n) is not int or n < 0 for n in counts) or not sum(counts):
            raise BudgetExceeded("missing provider token accounting")
        if sum(counts) > self.bound or counts[1] > self.prices.output_tokens:
            raise BudgetExceeded("provider exceeded reservation")
        cost = result.get("cost_usd")
        if cost is not None and (not math.isfinite(cost) or cost < 0
                                 or cost * 1e6 > self.bound * self.prices.per_token):
            raise BudgetExceeded("provider exceeded price ceiling")
        self.tokens += sum(counts)
        self.cost += sum(counts) * self.prices.per_token
        return dict(input_tokens=counts[0], output_tokens=counts[1], total_tokens=sum(counts))
