"""
Embedding service — wraps OpenAI / Cohere with a consistent interface.
Chunks long documents into ~500 token pieces before embedding.
"""
from __future__ import annotations

import re
from typing import Generator

import tiktoken
from config import settings


_tokenizer = tiktoken.get_encoding("cl100k_base")
CHUNK_TOKENS = 500
CHUNK_OVERLAP = 50


def chunk_text(text: str) -> Generator[str, None, None]:
    tokens = _tokenizer.encode(text)
    start = 0
    while start < len(tokens):
        end = min(start + CHUNK_TOKENS, len(tokens))
        yield _tokenizer.decode(tokens[start:end])
        start += CHUNK_TOKENS - CHUNK_OVERLAP


async def get_embedding(text: str) -> list[float]:
    if settings.embedding_provider == "openai":
        return await _openai_embed(text)
    if settings.embedding_provider == "cohere":
        return await _cohere_embed(text)
    raise ValueError(f"Unknown embedding provider: {settings.embedding_provider}")


async def _openai_embed(text: str) -> list[float]:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=text[:8000],
    )
    return response.data[0].embedding


async def _cohere_embed(text: str) -> list[float]:
    import cohere
    client = cohere.AsyncClient(settings.cohere_api_key)
    response = await client.embed(
        texts=[text],
        model="embed-english-v3.0",
        input_type="search_query",
    )
    return response.embeddings[0]


async def embed_document_chunks(text: str) -> list[tuple[int, str, list[float]]]:
    """Return list of (chunk_index, chunk_text, embedding) for a full document."""
    results = []
    for idx, chunk in enumerate(chunk_text(text)):
        embedding = await get_embedding(chunk)
        results.append((idx, chunk, embedding))
    return results
