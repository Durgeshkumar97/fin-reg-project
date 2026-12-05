"""Retrieve top-k chunks and ask the LLM to answer only from them, with citations."""
from functools import lru_cache

import litellm
from fastembed import TextEmbedding
from litellm import ModelResponse
from qdrant_client import QdrantClient

from fin_reg_copilot import config

PROMPT = """You answer questions about financial regulatory documents.
Use ONLY the context below. If the answer is not in the context, say "I don't know based on the documents."
Cite sources like [file.pdf p.3] after each claim.

Context:
{context}

Question: {question}
Answer:"""


@lru_cache
def _embedder():
    """Load the embedding model once and reuse it."""
    return TextEmbedding(config.EMBED_MODEL, cache_dir=str(config.EMBED_CACHE))


@lru_cache
def _client():
    """Open the local Qdrant database once and reuse it."""
    return QdrantClient(path=str(config.QDRANT_PATH))


def retrieve(question, k=config.TOP_K):
    """Return the k chunks most similar to the question, with their similarity scores."""
    qvec = next(iter(_embedder().embed([question]))).tolist()
    hits = _client().query_points(config.COLLECTION, query=qvec, limit=k).points
    return [{**h.payload, "score": round(h.score, 3)} for h in hits]


def page_label(chunk):
    """Format a chunk's page as 'p.6', or 'p.6-7' when the chunk crosses a page boundary."""
    start = chunk["page"]
    end = chunk.get("page_end", start)
    return f"p.{start}" if end == start else f"p.{start}-{end}"


def answer(question):
    """Answer a question from the retrieved chunks and return the answer with its sources."""
    if not config.LLM_MODEL:
        raise RuntimeError("Set LLM_MODEL in .env")
    chunks = retrieve(question)
    context = "\n\n".join(f"[{c['source']} {page_label(c)}]\n{c['text']}" for c in chunks)
    resp = litellm.completion(
        model=config.LLM_MODEL,
        messages=[{"role": "user", "content": PROMPT.format(context=context, question=question)}],
        temperature=0,
        # LiteLLM's model map wrongly says this model doesn't support temperature;
        # the API accepts it (tested 24 Nov 2026).
        allowed_openai_params=["temperature"],
        # Retry transient provider errors (e.g. 503 "high demand") before failing.
        num_retries=3,
    )
    # completion() is typed as "response or stream"; without stream=True it is always a response.
    assert isinstance(resp, ModelResponse)
    return {"answer": resp.choices[0].message.content, "sources": chunks}