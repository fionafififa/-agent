"""Lightweight text splitter based on tiktoken token counting.

Splits text into roughly equal-sized chunks (by token count) while
respecting natural sentence/paragraph boundaries where possible.

Usage:
    from app.utils.text_splitter import TextSplitter
    chunks = TextSplitter.split_text(long_text, chunk_size=500, overlap=50)
"""

import re
from typing import List


# Try to import tiktoken; fall back to character-based approximation.
try:
    import tiktoken

    _ENCODING = tiktoken.get_encoding("cl100k_base")

    def _count_tokens(text: str) -> int:
        return len(_ENCODING.encode(text))

except ImportError:

    def _count_tokens(text: str) -> int:
        """Rough approximation: ~1.5 chars per token for Chinese, ~4 chars for English."""
        # Count CJK characters (≈1 token each) and non-CJK (≈0.25 tokens each)
        cjk = sum(1 for c in text if "一" <= c <= "鿿" or "　" <= c <= "〿")
        non_cjk = len(text) - cjk
        return cjk + max(1, non_cjk // 4)


# Natural boundary patterns (ordered by priority)
_BOUNDARY = re.compile(
    r"([。！？\n]{1,3})"  # Chinese sentence endings / newlines
)

_MIN_CHUNK_TOKENS = 50  # Don't create chunks smaller than this unless it's the last one


class TextSplitter:
    """Splits long text into overlapping chunks for embedding."""

    @staticmethod
    def split_text(
        text: str,
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> List[str]:
        """Split *text* into chunks of approximately *chunk_size* tokens,
        with *overlap* tokens of context between adjacent chunks.

        Args:
            text: The input text to split.
            chunk_size: Target max tokens per chunk.
            overlap: Number of tokens to overlap between chunks.

        Returns:
            List of chunk strings.
        """
        if not text or not text.strip():
            return []

        # Step 1: split into sentences at natural boundaries
        sentences = _split_sentences(text)
        if not sentences:
            return []

        # Step 2: merge sentences into chunks by token budget
        chunks: List[str] = []
        current: List[str] = []
        current_tokens = 0

        for sent in sentences:
            sent_tokens = _count_tokens(sent)

            # If a single sentence exceeds chunk_size, force-split it
            if sent_tokens > chunk_size:
                # Flush current chunk first
                if current:
                    chunks.append("".join(current))
                    current = []
                    current_tokens = 0

                # Force-split the long sentence by character windows
                sub_chunks = _force_split_long_sentence(sent, chunk_size, overlap)
                chunks.extend(sub_chunks)
                continue

            # Can we add this sentence?
            if current_tokens + sent_tokens <= chunk_size:
                current.append(sent)
                current_tokens += sent_tokens
            else:
                # Flush current chunk
                if current:
                    chunks.append("".join(current))

                # Start new chunk with overlap — carry over last ~overlap tokens
                # from the previous chunk
                if overlap > 0 and current:
                    overlap_text = _extract_overlap(current, overlap)
                    current = [overlap_text, sent]
                    current_tokens = _count_tokens(overlap_text) + sent_tokens
                else:
                    current = [sent]
                    current_tokens = sent_tokens

        # Flush remaining
        if current:
            chunks.append("".join(current))

        return chunks


def _split_sentences(text: str) -> List[str]:
    """Split text at Chinese/English sentence boundaries, keeping the delimiters."""
    parts = _BOUNDARY.split(text)
    sentences: List[str] = []
    buf = ""
    for part in parts:
        if not part:
            continue
        buf += part
        if _BOUNDARY.fullmatch(part):
            sentences.append(buf)
            buf = ""
    if buf.strip():
        sentences.append(buf)
    # If the regex didn't catch any boundaries, split by newlines
    if len(sentences) <= 1:
        sentences = [ln + "\n" for ln in text.split("\n") if ln.strip()]
        if not sentences:
            sentences = [text]
    return sentences


def _extract_overlap(sentences: List[str], overlap_tokens: int) -> str:
    """Extract ~overlap_tokens worth of text from the end of sentences list."""
    collected = ""
    collected_tokens = 0
    for s in reversed(sentences):
        s_tokens = _count_tokens(s)
        if collected_tokens + s_tokens > overlap_tokens * 2:
            # Take a suffix of this sentence
            needed = overlap_tokens - collected_tokens
            if needed > 0:
                collected = _token_suffix(s, needed) + collected
            break
        collected = s + collected
        collected_tokens += s_tokens
        if collected_tokens >= overlap_tokens:
            break
    return collected


def _token_suffix(text: str, target_tokens: int) -> str:
    """Return a suffix of *text* that is roughly *target_tokens* tokens long."""
    if _count_tokens(text) <= target_tokens:
        return text
    # Walk backwards
    chars = list(text)
    suffix = []
    tokens = 0
    for ch in reversed(chars):
        suffix.append(ch)
        tokens = _count_tokens("".join(reversed(suffix)))
        if tokens >= target_tokens:
            break
    return "".join(reversed(suffix))


def _force_split_long_sentence(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Split a single over-long sentence into fixed-size character windows."""
    chunks = []
    step = max(1, int(len(text) * (chunk_size - overlap) / max(1, _count_tokens(text))))
    start = 0
    while start < len(text):
        end = min(start + step + overlap, len(text))
        chunks.append(text[start:end])
        start += step
    return chunks
