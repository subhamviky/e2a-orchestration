"""Expose only explicitly registered, projected reads to the model."""
import asyncio
from dataclasses import dataclass
import json
from typing import Callable

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=256)


@dataclass(frozen=True)
class Read:
    description: str
    project: Callable
    cost_micros: int = 0


def wrap(name, spec, scoped, turn, redact):
    async def read(query: str):
        try:
            with turn.budget.reserve("tool", depth=turn.depth, cost_micros=spec.cost_micros) as deadline:
                async with asyncio.timeout(deadline.remaining()):
                    result = await scoped.acall(name, {"query": query})
                if not result.get("physical_success"):
                    raise PermissionError("read unavailable")
                text = redact(spec.project(result))
                if not isinstance(text, str) or not text or len(text.encode()) > 2048:
                    raise ValueError("invalid evidence")
                data = {"source": name, "untrusted_data": text}
                turn.evidence.append(data)
                return json.dumps(data)
        except BaseException:
            turn.failed = True
            raise

    return StructuredTool.from_function(coroutine=read, name=name, args_schema=Query,
                                        description=spec.description)
