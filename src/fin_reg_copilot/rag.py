"""Retrieve top-k chunks and ask the LLM to answer only from them, with citations."""
import atexit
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
because a source is rescinded. If sources disagree, follow the one that is in force.
If an in-force source says the same thing as a rescinded source, cite only the in-force source;
if only a rescinded source has the answer, answer from it and cite it. If any claim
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


def _close_client():
    """Close the Qdrant client at exit, if it was opened, before the interpreter shuts down."""
    if _client.cache_info().currsize:
        _client().close()


atexit.register(_close_client)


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

_MONTHS = {"jan": "january", "feb": "february", "mar": "march", "apr": "april", "may": "may",
           "jun": "june", "jul": "july", "aug": "august", "sep": "september", "oct": "october",
           "nov": "november", "dec": "december"}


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


def _doc_terms(name):
    """Split 'mf_categorization_feb2026.pdf' into (['categorization'], 'feb', '2026')."""
    parts = name.removesuffix(".pdf").split("_")[1:]
    match = re.fullmatch(r"([a-z]{3})(\d{4})", parts[-1])
    if not match:
        return [], None, None
    return parts[:-1], match.group(1), match.group(2)


def named_docs(question):
    """Return the non-Master-Circular documents the question names by topic and month-year."""
    q = question.lower()
    found = []
    for name in SOURCES:
        if "master_circular" in name:
            continue
        topics, mon, year = _doc_terms(name)
        if not mon:
            continue
        month_ok = year in q and (_MONTHS[mon] in q or re.search(rf"\b{mon}\b", q))
        topic_ok = any(t[:6] in q for t in topics)
        if month_ok and topic_ok:
            found.append(name)
    return found


_MONTH_WORDS = "|".join(sorted({*_MONTHS, *_MONTHS.values()}, key=len, reverse=True))


def content_query(question, named):
    """Remove the document reference from a question: status, month, year, topic words, 'circular'.

    Used to rank chunks inside a named document by what the question asks rather than by how it
    names the document (ADR-0014 follow-up).
    """
    topics = {t for name in named for t in _doc_terms(name)[0]}
    parts = [_MONTH_WORDS, r"20\d\d", "rescinded", "circular", "under the",
             *(re.escape(t[:6]) + r"\w*" for t in topics)]
    out = re.sub(r"\b(" + "|".join(parts) + r")\b", " ", question, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", out).strip(" ,")


def _named_best(question, named, model, n):
    """Rank every chunk of the named documents against the content of the question; return the best n."""
    _, chunks = _bm25_index()
    pool = [c for c in chunks if c["source"] in named]
    if not pool or not n:
        return []
    scores = _reranker(model).rerank(content_query(question, named), [c["text"] for c in pool])
    ranked = sorted(zip(pool, scores, strict=True), key=lambda x: x[1], reverse=True)
    return [{**c, "rerank_score": round(float(s), 3)} for c, s in ranked[:n]]


def _select(candidates, k, cap, named, reserve):
    """Return the top k in rank order, reserving up to `reserve` places for named documents.

    Named documents are exempt from the rescinded cap; the other places follow _limit_rescinded.
    """
    if not named or not reserve:
        return _limit_rescinded(candidates, k, cap)
    reserved = [i for i, c in enumerate(candidates) if c["source"] in named][:reserve]
    picked, rescinded = list(reserved), 0
    for i, c in enumerate(candidates):
        if len(picked) == k:
            break
        if i in reserved:
            continue
        if c["source"] in RESCINDED and c["source"] not in named:
            if cap is not None and rescinded >= cap:
                continue
            rescinded += 1
        picked.append(i)
    return [candidates[i] for i in sorted(picked)]


def retrieve(question, k=config.TOP_K, rerank_model=None, hybrid=None, rescinded_cap=None,
             named_reserve=None, named_rerank=None):
    """Return the k best chunks.

    hybrid: merge vector and BM25 candidates with RRF (None uses config.HYBRID).
    rerank_model: re-score candidates with a cross-encoder (None uses config.RERANK_MODEL,
    "" disables reranking).
    rescinded_cap: at most this many chunks from rescinded sources (None uses
    config.RESCINDED_CAP; a value of k or more means no cap).
    named_reserve: places in the top k kept for chunks of a document the question names by
    topic and month-year (None uses config.NAMED_RESERVE; 0 disables).
    named_rerank: choose the reserved chunks by ranking all chunks of the named document against
    the question without its document reference (None uses config.NAMED_RERANK).
    """
    model = config.RERANK_MODEL if rerank_model is None else rerank_model
    use_hybrid = config.HYBRID if hybrid is None else hybrid
    cap = config.RESCINDED_CAP if rescinded_cap is None else rescinded_cap
    reserve = config.NAMED_RESERVE if named_reserve is None else named_reserve
    named = named_docs(question) if reserve else []
    if not model and not use_hybrid and cap is None and not named:
        return dense_search(question, k)

    n = max(k, config.RERANK_CANDIDATES)
    candidates = dense_search(question, n)
    if use_hybrid:
        candidates = rrf_merge([candidates, bm25_search(question, n)])
    if not model:
        return _select(candidates, k, cap, named, reserve)

    scores = _reranker(model).rerank(question, [c["text"] for c in candidates])
    for chunk, score in zip(candidates, scores):
        chunk["rerank_score"] = round(float(score), 3)
    candidates.sort(key=lambda c: c["rerank_score"], reverse=True)
    use_named_rerank = config.NAMED_RERANK if named_rerank is None else named_rerank
    if named and use_named_rerank:
        best = _named_best(question, named, model, reserve)
        best_ids = {c["id"] for c in best}
        candidates = best + [c for c in candidates if c["id"] not in best_ids]
    return _select(candidates, k, cap, named, reserve)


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