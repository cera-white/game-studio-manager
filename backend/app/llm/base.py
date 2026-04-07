from typing import Protocol

from app.llm.types import AssistantStep, ChatMessage, ToolDefinition


class LLMClient(Protocol):
    def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
        *,
        model: str,
    ) -> AssistantStep: ...
