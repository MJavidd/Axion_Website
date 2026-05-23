"""
RAG Retriever — Searches the FAISS index for the most relevant knowledge chunks.
"""

import numpy as np
import faiss
from openai import OpenAI
from config import OPENAI_API_KEY, EMBEDDING_MODEL, TOP_K_RESULTS

client = OpenAI(api_key=OPENAI_API_KEY)

# Global index + chunks (loaded once at startup)
_index = None
_chunks = None


def init_retriever(index, chunks):
    """Initialize the retriever with a preloaded index and chunks."""
    global _index, _chunks
    _index = index
    _chunks = chunks


def retrieve(query: str, top_k: int = TOP_K_RESULTS) -> list[dict]:
    """
    Embed the query, search the FAISS index, and return the top-K relevant chunks.
    Returns a list of chunk dicts with added 'score' field.
    """
    if _index is None or _chunks is None:
        return []

    # Embed the query
    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=[query]
    )
    query_vector = np.array([response.data[0].embedding], dtype=np.float32)
    faiss.normalize_L2(query_vector)

    # Search
    scores, indices = _index.search(query_vector, top_k)

    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx >= 0 and score > 0.2:  # Minimum relevance threshold
            chunk = dict(_chunks[idx])
            chunk["score"] = float(score)
            results.append(chunk)

    return results


def format_context(chunks: list[dict]) -> str:
    """Format retrieved chunks into a context string for the AI prompt."""
    if not chunks:
        return "No specific information found in the knowledge base."

    parts = []
    for chunk in chunks:
        parts.append(f"[{chunk['category']} — {chunk['title']}]\n{chunk['content']}")

    return "\n\n---\n\n".join(parts)
