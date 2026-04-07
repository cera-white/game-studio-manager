from typing import Literal

from app.llm.anthropic_llm import AnthropicLLM
from app.llm.base import LLMClient
from app.llm.openai_llm import OpenAILLM


def get_llm_client(
    provider: Literal["openai", "anthropic"],
    *,
    openai_api_key: str,
    anthropic_api_key: str,
) -> LLMClient:
    if provider == "openai":
        if not openai_api_key.strip():
            raise ValueError("OPENAI_API_KEY is not set")
        return OpenAILLM(openai_api_key)
    if provider == "anthropic":
        if not anthropic_api_key.strip():
            raise ValueError("ANTHROPIC_API_KEY is not set")
        return AnthropicLLM(anthropic_api_key)
    raise ValueError(f"Unknown LLM provider: {provider}")
