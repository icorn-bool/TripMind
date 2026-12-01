"""Shared embedding factory for system and per-user knowledge collections."""
from functools import lru_cache
from ..config import settings


@lru_cache(maxsize=4)
def create_embeddings(api_key: str | None = None):
    if settings.EMBEDDING_PROVIDER == "local":
        from langchain_community.embeddings import FastEmbedEmbeddings
        return FastEmbedEmbeddings(model_name=settings.EMBEDDING_LOCAL_MODEL,
                                   cache_dir=settings.EMBEDDING_CACHE_DIR,
                                   threads=4, batch_size=16,
                                   providers=["CPUExecutionProvider"])
    if settings.EMBEDDING_PROVIDER == "dashscope":
        from langchain_community.embeddings import DashScopeEmbeddings
        key = api_key or settings.DASHSCOPE_API_KEY
        if not key:
            raise ValueError("DashScope embedding requires DASHSCOPE_API_KEY; use EMBEDDING_PROVIDER=local for local inference")
        return DashScopeEmbeddings(model=settings.EMBEDDING_MODEL, dashscope_api_key=key)
    raise ValueError("EMBEDDING_PROVIDER must be local or dashscope")
