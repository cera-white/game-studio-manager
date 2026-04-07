import json
from typing import Any

from anthropic import Anthropic

from app.llm.types import AssistantStep, ChatMessage, ToolCall, ToolDefinition


def _split_system_and_rest(
    messages: list[ChatMessage],
) -> tuple[str, list[ChatMessage]]:
    system_parts: list[str] = []
    rest: list[ChatMessage] = []
    for m in messages:
        if m.role == "system":
            system_parts.append(m.content or "")
        else:
            rest.append(m)
    return "\n\n".join(p for p in system_parts if p).strip(), rest


def _to_anthropic_messages(rest: list[ChatMessage]) -> list[dict[str, Any]]:
    """Fold our linear chat into Anthropic message blocks."""
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(rest):
        m = rest[i]
        if m.role == "user":
            out.append({"role": "user", "content": m.content or ""})
            i += 1
        elif m.role == "assistant":
            blocks: list[dict[str, Any]] = []
            if m.content:
                blocks.append({"type": "text", "text": m.content})
            if m.tool_calls:
                for tc in m.tool_calls:
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.id,
                            "name": tc.name,
                            "input": tc.arguments,
                        }
                    )
            out.append({"role": "assistant", "content": blocks})
            i += 1
        elif m.role == "tool":
            result_blocks: list[dict[str, Any]] = []
            while i < len(rest) and rest[i].role == "tool":
                tm = rest[i]
                result_blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tm.tool_call_id or "",
                        "content": tm.content or "",
                    }
                )
                i += 1
            out.append({"role": "user", "content": result_blocks})
        else:
            i += 1
    return out


def _to_anthropic_tools(tools: list[ToolDefinition]) -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "description": t.description,
            "input_schema": t.parameters,
        }
        for t in tools
    ]


class AnthropicLLM:
    def __init__(self, api_key: str) -> None:
        self._client = Anthropic(api_key=api_key)

    def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
        *,
        model: str,
    ) -> AssistantStep:
        system, rest = _split_system_and_rest(messages)
        anth_msgs = _to_anthropic_messages(rest)
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": 8192,
            "system": system or "You are a helpful assistant.",
            "messages": anth_msgs,
        }
        if tools:
            kwargs["tools"] = _to_anthropic_tools(tools)

        resp = self._client.messages.create(**kwargs)
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in resp.content:
            btype = getattr(block, "type", None)
            if btype == "text":
                text_parts.append(getattr(block, "text", "") or "")
            elif btype == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=getattr(block, "id", "") or "",
                        name=getattr(block, "name", "") or "",
                        arguments=dict(getattr(block, "input", {}) or {}),
                    )
                )
        text = "\n".join(text_parts).strip() or None
        return AssistantStep(text=text, tool_calls=tool_calls)
