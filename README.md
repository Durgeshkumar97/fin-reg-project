# fin-reg-copilot

![CI](https://github.com/Durgeshkumar97/fin-reg-project/actions/workflows/ci.yml/badge.svg)

Question answering over SEBI mutual fund circulars, with page-level citations.
A retrieval-augmented generation (RAG) pipeline built and measured step by step:
every change is backed by an eval run and an Architecture Decision Record (ADR).

> Not legal or investment advice. Answers come only from the indexed circulars and may be incomplete.

## Results

Current version (**v1.0**, frozen 23 Dec 2026): 6 SEBI mutual fund PDFs, 1,718 chunks; hybrid search,
cross-encoder reranker, rescinded-source cap and named-document reserve
([ADR-0013](docs/adr/0013-rescinded-duplicates.md) to
[ADR-0016](docs/adr/0016-named-document-content-rerank.md)).

| Set                 | Cases | Correct          | Partial | Wrong | Page hit@5 | Evidence hit@5 | Run                               |
| ------------------- | ----- | ---------------- | ------- | ----- | ---------- | -------------- | --------------------------------- |
| Main                | 63    | **61 (97%)**     | 0       | 2     | 58/58      | 56/58          | `run_20261222-1612`               |
| Held-out (run once) | 20    | **18 (90%)**     | 0       | 2     | 17/18      | 15/18          | `run_20261222-1712-heldout_cases` |
| Agent (tool use)    | 19    | **19 (100%)**    | 0       | 0     | –          | –              | `agent_agent_20261223-1726`       |

Page and evidence hit count only questions with an expected page (negative questions have none).

**How to read these numbers**

- Run-to-run noise on the main set is about ±4 cases, so single-case changes are not significant.
- The sets are small: 95% Wilson lower bounds are about 89% (main 61/63), 70% (held-out 18/20)
  and 83% (agent 19/19).
- Held-out misses: #115 (the right page is not retrieved) and #116 (right page, needed sentence missing).
- The judge is the same model as the generator; spot checks agreed with a human reviewer 8/8.

### History (earlier corpus: 5 PDFs, 74 chunks; 61 main and 21 held-out questions)

Not directly comparable with the current numbers: the corpus and the case sets changed
([ADR-0011](docs/adr/0011-corpus-currency-and-tool-fixes.md),
[ADR-0012](docs/adr/0012-current-regulatory-corpus.md)).

| Step                                     | ADR                                              | Correct (main, n=61) | Wrong | Evidence hit@5 |
| ---------------------------------------- | ------------------------------------------------ | -------------------- | ----- | -------------- |
| Baseline: per-page chunks, vector search | [0002](docs/adr/0002-baseline-eval.md)           | 49 (80%)             | 8     | –              |
| Chunks cross page boundaries             | [0003](docs/adr/0003-cross-page-chunking.md)     | 53 (87%)             | 4     | 51/56          |
| + Cross-encoder reranker                 | [0005](docs/adr/0005-reranker.md)                | 55 (90%)             | 2     | 53/56          |
| + Hybrid search (BM25 + vector, RRF)     | [0006](docs/adr/0006-hybrid-search.md)           | 55–56 (90–92%)       | 0–1   | 54/56          |
| + Complete-answer prompt                 | [0007](docs/adr/0007-complete-answers-prompt.md) | **58 (95%)**         | **0** | 54/56          |
| **Held-out set (n=21), single run**      | [0008](docs/adr/0008-heldout-eval.md)            | **21 (100%)**        | 0     | 18/18          |

Evidence hit@5 was introduced after the baseline ([ADR-0004](docs/adr/0004-evidence-hit-metric.md)).

**How to read the history numbers**

- Run-to-run noise on the main set is about ±4 cases at baseline, so single-case changes are not significant.
- The held-out score shows no sign of overfitting to the main set; it does not prove 100% accuracy
  (95% Wilson lower bound for 21/21 is about 85%, and its questions were written from the document text).
- The judge is the same model as the generator; spot checks agreed with a human reviewer 8/8.

### Metrics

- **Correct / Partial / Wrong:** an LLM judge compares the answer with the human-written expected answer.
  Negative questions are scored by rule: the answer must say it does not know.
- **Page hit@5:** an expected source page lies inside one of the 5 retrieved chunks.
- **Evidence hit@5:** every human-chosen evidence quote appears word for word in the retrieved text.
  Stricter than page hit, because a chunk can sit on the right page but miss the needed sentence.

## How it works

```
Ingest:   PDFs -> pypdf text -> 1000-char chunks (150 overlap, may cross pages)
               -> bge-small-en-v1.5 embeddings -> Qdrant (local)

Query:    question -> vector top-20 + BM25 top-20 -> Reciprocal Rank Fusion
               -> jina-reranker-v1-tiny-en -> top 5 chunks
               -> Gemini 3.5 Flash-Lite via LiteLLM
               -> answer from context only, cited as [file.pdf p.N]
```

| Part           | Choice                                                                             |
| -------------- | ---------------------------------------------------------------------------------- |
| PDF parsing    | pypdf                                                                              |
| Embeddings     | fastembed, `BAAI/bge-small-en-v1.5` (runs locally on CPU)                          |
| Vector store   | Qdrant, local embedded mode                                                        |
| Keyword search | rank-bm25                                                                          |
| Reranker       | `jinaai/jina-reranker-v1-tiny-en` (Apache-2.0)                                     |
| LLM            | `gemini/gemini-3.5-flash-lite` through LiteLLM (provider can be swapped in `.env`) |
| API            | FastAPI                                                                            |
| Tooling        | uv, ruff, pytest, GitHub Actions, Docker                                           |

## Quickstart

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone git@github.com:Durgeshkumar97/fin-reg-project.git
cd fin-reg-project
uv sync
cp .env.example .env          # add your GEMINI_API_KEY
mkdir -p data/raw             # put the circular PDFs here (from sebi.gov.in)
uv run python -m fin_reg_copilot.ingest
uv run uvicorn fin_reg_copilot.api:app --reload
```

The PDFs, the index and model caches live in `data/`, which is not committed.

### API

| Method | Path        | Purpose                                      |
| ------ | ----------- | -------------------------------------------- |
| GET    | `/health`   | Liveness check                               |
| POST   | `/retrieve` | Top chunks for a question (no LLM call)      |
| POST   | `/ask`      | Cited answer plus the chunks it was based on |

```bash
curl -s -X POST localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the minimum investment in the underlying fund for a Fund of Funds scheme?"}'
```

### Docker

```bash
docker build -t fin-reg-copilot .
docker run --rm --env-file .env -v "$(pwd)/data:/app/data" \
  fin-reg-copilot uv run --no-sync python -m fin_reg_copilot.ingest
docker run --rm --env-file .env -v "$(pwd)/data:/app/data" -p 8000:8000 fin-reg-copilot
```

## Evaluation

```bash
uv run python scripts/preflight.py                                   # local checks, no LLM calls
uv run python scripts/run_eval.py                                    # main set
uv run python scripts/run_eval.py --cases tests/heldout_cases.jsonl  # held-out set (run once per frozen version)
uv run python scripts/verify_cases.py --cases tests/heldout_cases.jsonl  # human verification against PDF pages
uv run python scripts/compare_retrieval.py                           # retrieval setups, no LLM calls
uv run pytest -q                                                     # unit tests
```

Results are saved in `eval/results/`.

## Repository layout

```
src/fin_reg_copilot/   config, ingest, rag (retrieval + answer), metrics, api
scripts/               eval runner, case verifier, preflight, retrieval comparisons
tests/                 eval cases (main + held-out) and unit tests
eval/results/          every eval run and summary
docs/adr/              architecture decision records
src/fin_reg_copilot/   config, ingest, rag, metrics, rules, api; agent_*.py (one per framework)
scripts/               eval runners (RAG and agent), case verifier, preflight, comparisons
tests/                 eval cases (main, held-out, agent) and unit tests
eval/results/          every eval run and summary
experiments/crewai/    separate environment for CrewAI (dependency conflicts)
docs/adr/              architecture decision records
```

## Design decisions

| ADR                                                     | Decision                                                         |
| ------------------------------------------------------- | ---------------------------------------------------------------- |
| [0001](docs/adr/0001-baseline-stack.md)                 | Baseline stack                                                   |
| [0002](docs/adr/0002-baseline-eval.md)                  | Baseline eval: 61 human-verified cases, LLM judge                |
| [0003](docs/adr/0003-cross-page-chunking.md)            | Let chunks cross page boundaries                                 |
| [0004](docs/adr/0004-evidence-hit-metric.md)            | Evidence hit metric (stricter than page hit)                     |
| [0005](docs/adr/0005-reranker.md)                       | Cross-encoder reranker                                           |
| [0006](docs/adr/0006-hybrid-search.md)                  | Hybrid BM25 + vector search                                      |
| [0007](docs/adr/0007-complete-answers-prompt.md)        | Prompt asks for complete answers                                 |
| [0008](docs/adr/0008-heldout-eval.md)                   | Held-out evaluation set                                          |
| [0009](docs/adr/0009-baseline-agent.md)                 | Framework-free agent baseline and agent eval                     |
| [0010](docs/adr/0010-agent-framework-comparison.md)     | Agent framework comparison: LangGraph chosen                     |
| [0011](docs/adr/0011-corpus-currency-and-tool-fixes.md) | Corpus currency (rescinded circulars) and check_allocation fixes |
| [0012](docs/adr/0012-current-regulatory-corpus.md) | Current regulatory corpus: Master Circular in force, eval sets re-sourced |
| [0013](docs/adr/0013-rescinded-duplicates.md) | Cap rescinded chunks in the top k (cap 1) |
| [0014](docs/adr/0014-named-document-reserve.md) | Reserve a top-k place for a document the question names; reranker re-check |
| [0015](docs/adr/0015-cite-in-force-source.md) | Cite only the in-force source when a rescinded one says the same |
| [0016](docs/adr/0016-named-document-content-rerank.md) | Choose the named-document chunk by question content |

## Known limitations

- **Tables:** PDF text extraction loses column headers, so some table answers are incomplete (case #36).
- **Neighbouring chunk:** the needed sentence sits in a chunk ranked below the top 5 (case #28).
- **Negative questions:** one question whose answer is not in the documents still gets an answer
  instead of "I don't know" (case #59).
- **Evidence hit ignores the source:** a quote counts as found even when it comes from another
  document with the same wording, such as a rescinded circular repeating the Master Circular.
- **Named-document questions:** to pick a chunk inside a named document, the question's topic words
  are removed, which can also remove its subject (cases #40, #64;
  [ADR-0016](docs/adr/0016-named-document-content-rerank.md)).
- **Agent step limit:** case #212 needs 5 LLM calls; `MAX_STEPS` is 6.
- **Scale:** small corpus (6 PDFs, 1,718 chunks). Qdrant local mode allows one process at a time.
- **Rate limits:** the Gemini free tier allows 15 requests per minute, so a full eval run takes about 10 minutes.
- **Corpus currency:** 3 of the 6 source PDFs (categorization, gold/silver valuation, borrowing) were
  rescinded from 1 April 2026 by the SEBI Master Circular of 20 March 2026. Retrieval keeps at most
  one rescinded chunk unless the question names that document, and answers cite the in-force source
  when both say the same ([ADR-0011](docs/adr/0011-corpus-currency-and-tool-fixes.md),
  [ADR-0013](docs/adr/0013-rescinded-duplicates.md), [ADR-0015](docs/adr/0015-cite-in-force-source.md)).

## Agents

The same tool-calling agent is built five ways and compared on one eval
([ADR-0009](docs/adr/0009-baseline-agent.md), [ADR-0010](docs/adr/0010-agent-framework-comparison.md)).
Two tools: `search_circulars` (the RAG pipeline) and `check_allocation` (deterministic SEBI limits with
cited quotes; the LLM never does the compliance arithmetic).

Framework comparison: the earlier 20-case agent eval (allocation checks, RAG questions, both, out of scope,
and hard cases such as two funds in one question, fractions in words, a missing input and decimal
boundaries). The table below is from that set.

Current LangGraph agent on the 19-case set: 19/19 correct, 13/13 compliance verdicts, 2.05 LLM calls on
average (run `agent_agent_langgraph_20261223-1910`).

| Agent                                 | Correct | Compliance verdicts | Avg LLM calls | Code lines | Extra packages |
| ------------------------------------- | ------- | ------------------- | ------------- | ---------- | -------------- |
| Framework-free (LiteLLM tool calling) | 20/20   | 13/13               | 1.85          | 96\*       | 0              |
| **LangGraph** (explicit state graph)  | 20/20   | 13/13               | 1.90          | 77         | 19             |
| LangChain (`create_agent`)            | 20/20   | 13/13               | 1.90          | 63         | 20             |
| LlamaIndex (`FunctionAgent`)          | 18/20   | 13/13               | 1.90          | 68         | 31             |
| CrewAI (single agent)                 | 20/20   | 13/13               | 2.00          | 72         | 71             |

\* Includes the shared prompt, tool schemas and tool runner used by all versions.

**Decision: LangGraph.** Quality is at the ceiling for every framework, so the choice rests on integration
cost and control: fewest extra packages, no dependency conflicts, and every step of the agent is in our code,
which matters for a compliance tool. Notable findings:

- Gemini 3 needs its "thought signatures" sent back with tool results. LlamaIndex keeps them; LangChain,
  LangGraph and CrewAI drop them and work only because LiteLLM also embeds them in the tool call id.
- Current CrewAI conflicts with the main stack (openai, pydantic, qdrant-client, mcp), so it runs in a
  separate environment (`experiments/crewai`) with a verified identical retrieval index.
- Latency on the free tier varied about 5x with API load for the same code, so it was not used to compare.

```bash
uv run python -m fin_reg_copilot.agent_langgraph "Is a Balanced Hybrid Fund with 50% equity and 50% debt compliant?"
uv run python scripts/run_agent_eval.py --agent fin_reg_copilot.agent_langgraph
```
