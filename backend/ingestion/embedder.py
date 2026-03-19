"""
Embedding wrapper.
Tries Vultr Serverless Inference /embeddings endpoint first;
falls back to local sentence-transformers.
"""
from __future__ import annotations

from config import get_settings


def get_embeddings():
    """Return a LangChain Embeddings instance."""
    settings = get_settings()

    if settings.use_vultr_embeddings and settings.vultr_api_key:
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model="text-embedding-3-small",
            openai_api_base=settings.vultr_inference_url,
            openai_api_key=settings.vultr_api_key,
        )

    # Local fallback — runs on CPU, no API key required
    from langchain_community.embeddings import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(model_name=settings.embedding_model)
