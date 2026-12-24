"""Expose only explicitly registered, projected reads to the model."""
import asyncio
from dataclasses import dataclass
import json
import re
from typing import Callable

from e2a import CapabilityReadTool, CapabilityRegistry
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field


# LangChain passes its own values under these names, so a field of the model would be lost.
RESERVED = frozenset({"config", "run_manager", "self"})


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=256)


@dataclass(frozen=True)
class Read:
    description: str
    project: Callable
    cost_micros: int = 0


@dataclass(frozen=True)
class LogicalRead:
    registry: CapabilityRegistry
    capability_id: str
    version: int
    granted_implementations: frozenset[str]
    project: Callable
    features: frozenset[str] = frozenset()
    region: str | None = None
    max_attempts: int = 1

    def __post_init__(self):
        spec = self.registry.get(self.capability_id, self.version)
        if spec.risk == "material" or not callable(self.project):
            raise ValueError("a read-only capability and trusted projection are required")
        lost = sorted(RESERVED & spec.input_schema.model_json_schema().get("properties", {}).keys())
        if lost:
            raise ValueError(f"rename the input field(s) {lost} of {self.capability_id}: LangChain keeps these names for itself")
        if not isinstance(self.granted_implementations, (set, frozenset)):
            raise ValueError("explicit implementation grants required")
        grants = frozenset(self.granted_implementations)
        if not grants or not grants <= {binding.implementation_id for binding in spec.implementations}:
            raise ValueError("logical read requires grants for registered implementations")
        object.__setattr__(self, "granted_implementations", grants)
        object.__setattr__(self, "features", frozenset(self.features))

    def bind(self, identity, budget):
        return CapabilityReadTool(
            self.registry, self.capability_id, self.version, identity=identity, budget=budget,
            granted_implementations=self.granted_implementations, features=self.features,
            region=self.region, max_attempts=self.max_attempts,
        )


def wrap(name, spec, scoped, turn, redact):
    logical = isinstance(spec, LogicalRead)
    capability = spec.registry.get(spec.capability_id, spec.version) if logical else None
    if logical and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}", name):
        raise ValueError("invalid logical tool name")

    async def read(**arguments):
        try:
            async with asyncio.timeout(turn.ctx.deadline.remaining()), turn.slots:
                if logical:
                    # The core adapter reserves each actual read or delegation on the same ledger.
                    result = await scoped.acall(name, arguments)
                else:
                    with turn.budget.reserve("tool", depth=turn.depth, cost_micros=spec.cost_micros):
                        result = await scoped.acall(name, arguments)
            if not result.get("physical_success"):
                raise PermissionError("read unavailable")
            projected = spec.project(result["body"] if logical else result)
            text = redact(projected)
            if not isinstance(text, str) or not text or len(text.encode()) > 2048:
                raise ValueError("invalid evidence")
            data = {"source": name, "untrusted_data": text}
            if logical:
                data.update(capability_id=capability.capability_id, capability_version=capability.version)
            turn.evidence.append(data)
            return json.dumps(data)
        except BaseException:
            turn.failed = True
            raise

    # Keep raw JSON fields through LangChain. E2A validates the versioned
    # contract without intermediary coercion or loss of nested/aliased fields.
    return StructuredTool.from_function(
        coroutine=read, name=name, args_schema=capability.input_schema.model_json_schema() if logical else Query,
        description=capability.description if logical else spec.description,
    )
