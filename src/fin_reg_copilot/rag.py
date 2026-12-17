"""Retrieve top-k chunks and ask the LLM to answer only from them, with citations."""
import re
from functools import lru_cache

import litellm
from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from litellm import ModelResponse
from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from fin_reg_copilot import config
from fin_reg_copilot.sources import SOURCES, status_label

PROMPT = """You answer questions about financial regulatory documents.
Use ONLY the context below. If the answer is not in the context, say "I don't know based on the documents."
Answer completely: include every condition, exception, limit, number and date from the context
that applies to the question. If the context lists several items, list all of them.
Cite sources like [file.pdf p.3] after each claim.
Each source is labelled with its status. Answer the question from the context first; do not refuse
because a source is rescinded. If sources disagree, follow the one that is in force. If any claim
rests on a RESCINDED source, end the answer with one sentence saying so.

Context:
{context}

Question: {question}
Answer:"""


@lru_cache
def _embedder():
    """Load the embedding model once and reuse it."""
    return TextEmbedding(config.EMBED_MODEL, cache_dir=str(config.EMBED_CACHE))


@lru_cache
def _reranker(model_name):
    """Load a cross-encoder reranker once per model name and reuse it."""
    return TextCrossEncoder(model_name, cache_dir=str(config.EMBED_CACHE))


@lru_cache
def _client():
    """Open the local Qdrant database once and reuse it."""
    return QdrantClient(path=str(config.QDRANT_PATH))


def dense_search(question, n):
    """Return the n chunks whose embeddings are closest to the question."""
    qvec = next(iter(_embedder().embed([question]))).tolist()
    hits = _client().query_points(config.COLLECTION, query=qvec, limit=n).points
    return [{"id": h.id, **(h.payload or {}), "score": round(h.score, 3)} for h in hits]


def tokenize(text):
    """Lowercase word tokens for keyword search."""
    return re.findall(r"[a-z0-9]+", text.lower())


@lru_cache
def _bm25_index():
    """Build a BM25 index over every chunk in the collection (built once per process)."""
    points, _ = _client().scroll(config.COLLECTION, limit=100_000, with_payload=True)
    chunks = [{"id": p.id, **(p.payload or {})} for p in points]
    return BM25Okapi([tokenize(c["text"]) for c in chunks]), chunks


def bm25_search(question, n):
    """Return the n chunks with the highest BM25 keyword score for the question."""
    index, chunks = _bm25_index()
    scores = index.get_scores(tokenize(question))
    ranked = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:n]
    return [{**chunks[i], "bm25_score": round(float(scores[i]), 3)} for i in ranked]


def rrf_merge(result_lists, rrf_k=config.RRF_K):
    """Merge ranked lists with Reciprocal Rank Fusion: score = sum of 1 / (rrf_k + rank)."""
    fused, scores = {}, {}
    for results in result_lists:
        for rank, chunk in enumerate(results, 1):
            fused.setdefault(chunk["id"], {}).update(chunk)
            scores[chunk["id"]] = scores.get(chunk["id"], 0.0) + 1 / (rrf_k + rank)
    for cid, chunk in fused.items():
        chunk["rrf_score"] = round(scores[cid], 5)
    return sorted(fused.values(), key=lambda c: c["rrf_score"], reverse=True)


RESCINDED = {name for name, src in SOURCES.items() if src["status"] == "rescinded"}


def _limit_rescinded(candidates, k, cap):
    """Return the first k candidates, keeping at most cap from rescinded sources (ADR-0013).

    Candidates are in rank order; a rescinded chunk over the cap is skipped and the next candidate
    takes its place. cap=None returns the first k unchanged.
    """
    if cap is None:
        return candidates[:k]
    picked, rescinded = [], 0
    for chunk in candidates:
        if chunk["source"] in RESCINDED:
            if rescinded >= cap:
                continue
            rescinded += 1
        picked.append(chunk)
        if len(picked) == k:
            break
    return picked


def retrieve(question, k=config.TOP_K, rerank_model=None, hybrid=None, rescinded_cap=None):
    """Return the k best chunks.

    hybrid: merge vector and BM25 candidates with RRF (None uses config.HYBRID).
    rerank_model: re-score candidates with a cross-encoder (None uses config.RERANK_MODEL,
    "" disables reranking).
    rescinded_cap: at most this many chunks from rescinded sources (None uses
    config.RESCINDED_CAP; a value of k or more means no cap).
    """
    model = config.RERANK_MODEL if rerank_model is None else rerank_model
    use_hybrid = config.HYBRID if hybrid is None else hybrid
    cap = config.RESCINDED_CAP if rescinded_cap is None else rescinded_cap
    if not model and not use_hybrid and cap is None:
        return dense_search(question, k)

    n = max(k, config.RERANK_CANDIDATES)
    candidates = dense_search(question, n)
    if use_hybrid:
        candidates = rrf_merge([candidates, bm25_search(question, n)])
    if not model:
        return _limit_rescinded(candidates, k, cap)

    scores = _reranker(model).rerank(question, [c["text"] for c in candidates])
    for chunk, score in zip(candidates, scores):
        chunk["rerank_score"] = round(float(score), 3)
    candidates.sort(key=lambda c: c["rerank_score"], reverse=True)
    return _limit_rescinded(candidates, k, cap)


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
    context = "\n\n".join(
        f"[{c['source']} {page_label(c)} | {status_label(c['source'])}]\n{c['text']}" for c in chunks
    )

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