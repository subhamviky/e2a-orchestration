"""Async unary adapter. Native E2A owns all model transport and admission."""
from contextvars import ContextVar
from typing import Any
from pydantic import BaseModel, Field
from langchain_core.runnables import RunnableLambda
from e2a import BaseLLMAgentService, DelegatedRuntime
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool

_active = ContextVar("e2a_inference", default=False)
_KEPT = "e2a_provider_data"        # what a provider needs back with a tool result, by call id


def canonical(message):
    role = {"human": "user", "ai": "assistant", "tool": "tool", "system": "system"}.get(message.type)
    if not role or not isinstance(message.content, str):
        raise ValueError("unsupported role or content block")
    data = {"role": role, "content": message.content, "priority": 1}
    if role == "tool":
        data["tool_call_id"] = message.tool_call_id
    if role == "assistant" and message.tool_calls:
        kept = message.additional_kwargs.get(_KEPT, {})
        data["tool_calls"] = [dict(id=t["id"], name=t["name"], arguments=t["args"],
                                   **({"provider_data": kept[t["id"]]} if t["id"] in kept else {}))
                              for t in message.tool_calls]
    return data


class GovernedChatModel(BaseChatModel):
    service: Any = Field(exclude=True, repr=False)
    turn: Any = Field(exclude=True, repr=False)
    settings: dict = Field(exclude=True, repr=False)
    declarations: tuple = ()
    response_contract: dict | None = None
    disable_streaming: bool = True
    cache: bool = False

    @property
    def _llm_type(self):
        return "e2a-governed"

    def model_post_init(self, context):
        if not isinstance(self.service, BaseLLMAgentService) or isinstance(self.service, DelegatedRuntime):
            raise ValueError("native E2A service required")

    def bind_tools(self, tools, **kwargs):
        if kwargs and kwargs != {"tool_choice": None}:
            raise ValueError("unsupported binding options")
        declarations = tuple(convert_to_openai_tool(t)["function"] for t in tools)
        return self.model_copy(update={"declarations": declarations})

    def with_structured_output(self, schema, *, include_raw=False, **kwargs):
        if (not isinstance(schema, type) or not issubclass(schema, BaseModel)
                or include_raw or kwargs or self.declarations):
            raise ValueError("only standalone typed JSON output is supported")
        model = self.model_copy(update={"response_contract": schema.model_json_schema()})
        return model | RunnableLambda(lambda message: schema.model_validate_json(message.content, strict=True))

    def _generate(self, *args, **kwargs):
        raise NotImplementedError("use ainvoke on the E2A bridge")

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        if _active.get() or kwargs or stop:
            raise ValueError("recursive transport or unsupported options")
        token = _active.set(True)
        try:
            turn, ctx = self.turn, self.turn.ctx
            inputs = [canonical(m) for m in messages]
            tools = list(self.declarations)
            with turn.reserve(inputs, [tools, self.response_contract]) as deadline:
                result = await self.service.process_inference(
                    inputs, self.settings, response_schema=self.response_contract,
                    max_output_tokens=turn.prices.output_tokens, llm_max_retries=0,
                    bypass_cache=True, model_routes=[], dlp_enabled=True, tenant_id=ctx.tenant_id, correlation_id=ctx.correlation_id,
                    deadline=deadline, tools=tools, agent_name="AdaptiveEvidenceAgent")
                usage = turn.account(result)
            calls, kept = [], {}
            for call in result.get("tool_calls", []):
                name, identifier = call["name"], call["id"]
                if (name not in {t["name"] for t in tools} or not isinstance(identifier, str)
                        or not identifier or identifier in turn.seen or type(call["arguments"]) is not dict):
                    raise PermissionError("unknown or repeated tool call")
                turn.seen.add(identifier)
                calls.append(dict(name=name, id=identifier, args=call["arguments"]))
                if call.get("provider_data"):
                    kept[identifier] = call["provider_data"]
            if self.response_contract is not None:
                if not result.get("structured_output_valid") or calls:
                    raise ValueError("invalid structured response")
            elif result.get("structured_output") is not None:
                raise ValueError("unnegotiated structured response")
            answer = AIMessage(content=result.get("text", ""), tool_calls=calls, usage_metadata=usage,
                               additional_kwargs={_KEPT: kept} if kept else {},
                               response_metadata={"stop_reason": result.get("stop_reason")})
            return ChatResult(generations=[ChatGeneration(message=answer)])
        finally:
            _active.reset(token)
