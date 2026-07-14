"""OpenAI-compatible Chat Completions (LLM) client.

Thin wrapper around openai.AsyncOpenAI for chat-based LLM inference.
Supports any OpenAI-compatible provider (DeepSeek, OpenAI, etc.).

Usage:
    from app.utils.llm_client import LLMClient
    client = LLMClient(base_url="...", api_key="...", model="deepseek-chat")
    result = await client.chat([{"role": "user", "content": "你好"}])
    # result = {"content": "...", "token_count": 42}
"""

from typing import List, Dict, Optional, AsyncGenerator

from openai import AsyncOpenAI

from app.config import settings
from app.core.error_codes import ErrorCode
from app.utils.exceptions import AppException


class LLMClient:
    """Async client for OpenAI-compatible chat completions API."""

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        model: str = "",
    ):
        self.base_url = base_url or settings.LLM_BASE_URL
        self.api_key = api_key or settings.LLM_API_KEY
        self.model = model or settings.LLM_MODEL

        self._client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=120.0,
            max_retries=2,
        )

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> dict:
        """Send a chat completion request (non-streaming).

        Args:
            messages: List of {"role": "...", "content": "..."} dicts.
            temperature: Sampling temperature (0–2).
            max_tokens: Max tokens in the response.

        Returns:
            {"content": str, "token_count": int}

        Raises:
            AppException(CHAT_002): On API call failure.
        """
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as e:
            raise AppException(
                ErrorCode.CHAT_002,
                f"大模型调用失败: {e}",
            )

        choice = response.choices[0]
        return {
            "content": choice.message.content or "",
            "token_count": response.usage.total_tokens if response.usage else 0,
        }

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> AsyncGenerator[str, None]:
        """Send a streaming chat completion request.

        Yields content chunks as they arrive. Stops on error.
        """
        try:
            stream = await self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    yield delta.content
        except Exception:
            # Streaming errors are non-fatal — just stop yielding
            return


# Module-level singleton
_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Return the global LLMClient singleton."""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client


def set_llm_client(client: LLMClient) -> None:
    """Set the global LLMClient singleton (called from lifespan)."""
    global _llm_client
    _llm_client = client
