"""
RAG Embedder — Builds and persists the FAISS vector index from the AccessBank knowledge base.
"""

import json
import os
import pickle
import numpy as np
import faiss
from openai import OpenAI
from config import OPENAI_API_KEY, EMBEDDING_MODEL, KNOWLEDGE_BASE_PATH, FAISS_INDEX_PATH

client = OpenAI(api_key=OPENAI_API_KEY)


def embed_texts(texts: list[str]) -> np.ndarray:
    """Embed a list of texts using OpenAI embeddings."""
    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=texts
    )
    vectors = [item.embedding for item in response.data]
    return np.array(vectors, dtype=np.float32)


def build_index():
    """Load knowledge base, embed all chunks, build FAISS index, and save."""
    print("[KB] Loading AccessBank knowledge base...")
    with open(KNOWLEDGE_BASE_PATH, "r", encoding="utf-8") as f:
        chunks = json.load(f)

    texts = [f"{c['title']}: {c['content']}" for c in chunks]
    print(f"   → {len(texts)} knowledge chunks loaded.")

    print("[EMB] Generating embeddings...")
    embeddings = embed_texts(texts)
    print(f"   → Embeddings shape: {embeddings.shape}")

    # Build FAISS index (cosine similarity via L2 on normalized vectors)
    dimension = embeddings.shape[1]
    faiss.normalize_L2(embeddings)
    index = faiss.IndexFlatIP(dimension)  # Inner Product = cosine after normalization
    index.add(embeddings)

    # Save index and metadata
    os.makedirs(FAISS_INDEX_PATH, exist_ok=True)
    faiss.write_index(index, os.path.join(FAISS_INDEX_PATH, "index.faiss"))
    with open(os.path.join(FAISS_INDEX_PATH, "chunks.pkl"), "wb") as f:
        pickle.dump(chunks, f)

    print(f"[OK] FAISS index built with {index.ntotal} vectors → saved to {FAISS_INDEX_PATH}")
    return index, chunks


def load_index():
    """Load existing FAISS index and chunks from disk."""
    index_file = os.path.join(FAISS_INDEX_PATH, "index.faiss")
    chunks_file = os.path.join(FAISS_INDEX_PATH, "chunks.pkl")

    if not os.path.exists(index_file) or not os.path.exists(chunks_file):
        return None, None

    index = faiss.read_index(index_file)
    with open(chunks_file, "rb") as f:
        chunks = pickle.load(f)
    return index, chunks


def get_or_build_index():
    """Return existing index or build a new one."""
    index, chunks = load_index()
    if index is not None:
        print(f"[OK] Loaded existing FAISS index ({index.ntotal} vectors).")
        return index, chunks
    return build_index()
