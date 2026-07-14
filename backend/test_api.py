"""Quick API key verification — reads from project .env."""
import sys
sys.path.insert(0, ".")

import httpx
from app.config import settings

# ── Embedding ──
print(f"Embedding Base: {settings.EMBEDDING_BASE_URL}")
print(f"Embedding Model: {settings.EMBEDDING_MODEL}")
key_preview = settings.EMBEDDING_API_KEY
print(f"Embedding Key:  {key_preview[:12] if key_preview else '(empty)'}...")

print("\n=== 测试 Embeddings API ===")
try:
    r = httpx.post(
        f"{settings.EMBEDDING_BASE_URL}/embeddings",
        headers={"Authorization": f"Bearer {settings.EMBEDDING_API_KEY}", "Content-Type": "application/json"},
        json={"model": settings.EMBEDDING_MODEL, "input": ["hello"]},
        timeout=30,
    )
    print(f"Status: {r.status_code}")
    if r.status_code == 200:
        data = r.json()
        dims = len(data["data"][0]["embedding"])
        print(f"OK — 向量维度: {dims}")
    else:
        print(f"失败: {r.text[:500]}")
except Exception as e:
    print(f"请求异常: {e}")

# ── LLM ──
print(f"\nLLM Base: {settings.LLM_BASE_URL}")
print(f"LLM Model: {settings.LLM_MODEL}")
llm_key = settings.LLM_API_KEY
print(f"LLM Key:   {llm_key[:12] if llm_key else '(empty)'}...")

print("\n=== 测试 Chat API ===")
try:
    r = httpx.post(
        f"{settings.LLM_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {settings.LLM_API_KEY}", "Content-Type": "application/json"},
        json={"model": settings.LLM_MODEL, "messages": [{"role": "user", "content": "1+1=?"}], "max_tokens": 10},
        timeout=30,
    )
    print(f"Status: {r.status_code}")
    if r.status_code == 200:
        content = r.json()["choices"][0]["message"]["content"]
        print(f"OK — 回复: {content}")
    else:
        print(f"失败: {r.text[:500]}")
except Exception as e:
    print(f"请求异常: {e}")
