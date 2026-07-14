"""OpenAI-compatible Embeddings API client.

Thin wrapper around openai.AsyncOpenAI for generating text embeddings.
Supports any OpenAI-compatible provider (DeepSeek, OpenAI, etc.).

Usage:
    from app.utils.embedding import EmbeddingClient
    client = EmbeddingClient(base_url="...", api_key="...", model="text-embedding-3-small")
    vectors = await client.embed_texts(["文本1", "文本2"])
    query_vec = await client.embed_query("查询文本")
"""

from typing import List, Optional

from openai import AsyncOpenAI

from app.config import settings


class EmbeddingClient:
    """Async client for OpenAI-compatible embeddings API."""

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        model: str = "",
    ):
        self.base_url = base_url or settings.EMBEDDING_BASE_URL
        self.api_key = api_key or settings.EMBEDDING_API_KEY
        self.model = model or settings.EMBEDDING_MODEL

        self._client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=60.0,
            max_retries=2,
        )

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a batch of texts.

        Args:
            texts: List of text strings to embed.

        Returns:
            List of embedding vectors (each a list of floats).
        """
        if not texts:
            return []

        # Truncate very long texts to avoid exceeding model limits
        # (most embedding models have ~8192 token input limit)
        truncated = [t[:16000] for t in texts]

        response = await self._client.embeddings.create(
            model=self.model,
            input=truncated,
        )
        return [d.embedding for d in response.data]

    async def embed_query(self, text: str) -> List[float]:
        """Generate embedding for a single query text.

        Args:
            text: The query string.

        Returns:
            Embedding vector as a list of floats.
        """
        results = await self.embed_texts([text])
        return results[0] if results else []


# Module-level singleton — initialized at app startup
_embedding_client: Optional[EmbeddingClient] = None


def get_embedding_client() -> EmbeddingClient:
    """Return the global EmbeddingClient singleton.

    Raises:
        RuntimeError: If not yet initialized (should be set during app lifespan).
    """
    global _embedding_client
    if _embedding_client is None:
        # Auto-create with settings defaults if not explicitly set
        _embedding_client = EmbeddingClient()
    return _embedding_client


def set_embedding_client(client: EmbeddingClient) -> None:
    """Set the global EmbeddingClient singleton (called from lifespan)."""
    global _embedding_client
    _embedding_client = client
