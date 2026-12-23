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

| Set                                | Cases | Correct      | Partial | Wrong | Page hit@5 | Evidence hit@5 | Run                                   |
| ---------------------------------- | ----- | ------------ | ------- | ----- | ---------- | -------------- | ------------------------------------- |
| Main (used for tuning)             | 63    | **61 (97%)** | 0       | 2     | 58/58      | 56/58          | `run_20261222-1612`                   |
| Held-out (see note)                | 20    | **18 (90%)** | 0       | 2     | 17/18      | 15/18          | `run_20261222-1712-heldout_cases`     |
| Agent: framework-free (`agent.py`) | 19    | **18–19**    | 0–1     | 0     | –          | –              | see below                             |
| Agent: LangGraph (chosen)          | 19    | **19**       | 0       | 0     | –          | –              | `agent_agent_langgraph_20261223-1910` |

Page and evidence hit count only questions with an expected page (negative questions have none).

**How to read these numbers**

- **Main set:** every pipeline change was chosen on this set, so its score is optimistic.
- **Held-out (once per pipeline version; this set has now been run 5 times, so it is no longer fully unseen).**
  18/20 by answer, 17/20 by correct citation: #107 gives the right numbers for a Conservative Hybrid Fund but
  cites the Fund of Funds table (Master Circular p.341), not the fund's own rule (p.36).
- **Held-out misses:** #115 (the right page is not retrieved) and #116 (right page, needed sentence missing).
- **Agent:** 18–19 of 19 across the full runs since the last RAG change (22 Dec 2026): framework-free 18 correct
  and 1 partial (`agent_agent_20261222-1801`), then 19 (`agent_agent_20261223-1726`); LangGraph 19
  (`agent_agent_langgraph_20261223-1910`, one run).
- **Noise:** about ±4 cases on the main set, measured at the 4 Dec 2026 baseline (61 cases, old corpus), so
  single-case changes are not significant.
- **Small sets:** 95% Wilson lower bounds are about 89% (main 61/63), 70% (held-out 18/20) and 83% (agent 19/19).
- **Judge:** the same model as the generator. Spot checks on 8 Dec 2026 (old corpus) agreed with a human
  reviewer 8/8, but later runs showed judge errors (see [Known limitations](#known-limitations)).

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

### Metrics

- **Correct / Partial / Wrong:** an LLM judge compares the answer with the expected answer
  (main set: LLM-drafted from the source text, then human-verified against the PDFs).
  Negative questions are scored by rule: the answer must say it does not know.
- **Page hit@5:** an expected source page lies inside one of the 5 retrieved chunks.
- **Evidence hit@5:** every evidence quote chosen for the case appears word for word in the retrieved text.
  Stricter than page hit, because a chunk can sit on the right page but miss the needed sentence.

## How it works

```
Ingest:   PDFs -> pypdf text -> 1000-char chunks (150 overlap, may cross pages)
               -> bge-small-en-v1.5 embeddings -> Qdrant (local)

Query:    question -> vector top-20 + BM25 top-20 -> Reciprocal Rank Fusion
               -> jina-reranker-v1-tiny-en
               -> at most 1 chunk from rescinded circulars; 1 place reserved for a
                  document the question names -> top 5 chunks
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
git clone https://github.com/Durgeshkumar97/fin-reg-project.git
cd fin-reg-project
uv sync
cp .env.example .env          # add your GEMINI_API_KEY
mkdir -p data/raw             # put the 6 PDFs listed below here
uv run python -m fin_reg_copilot.ingest
uv run uvicorn fin_reg_copilot.api:app --reload
```

The PDFs, the index and model caches live in `data/`, which is not committed. Save the PDFs under exactly
these names: the in-force status and named-document retrieval depend on them.

| File in `data/raw/`                        | SEBI document                                              | Status    |
| ------------------------------------------ | ---------------------------------------------------------- | --------- |
| `mf_master_circular_mar2026.pdf`           | [Master Circular for Mutual Funds, 20 Mar 2026][mc]        | In force  |
| `mf_intraday_borrowing_jul2026.pdf`        | [Intraday borrowing facility, 10 Jul 2026][intraday]       | In force  |
| `mf_distributor_certification_jul2026.pdf` | [Certification for distribution of SIFs, 21 Jul 2026][sif] | In force  |
| `mf_categorization_feb2026.pdf`            | [Categorization and rationalization, 26 Feb 2026][cat]     | Rescinded |
| `mf_gold_silver_valuation_feb2026.pdf`     | [Valuation of physical gold and silver, 26 Feb 2026][gold] | Rescinded |
| `mf_borrowing_mar2026.pdf`                 | [Borrowing by mutual funds, 13 Mar 2026][borrowing]        | Rescinded |

[mc]: https://www.sebi.gov.in/legal/master-circulars/mar-2026/master-circular-for-mutual-funds_100491.html
[intraday]: https://www.sebi.gov.in/legal/circulars/jul-2026/intraday-borrowing-facility-availed-by-mutual-funds_102762.html
[sif]: https://www.sebi.gov.in/legal/circulars/jul-2026/certification-requirements-for-distribution-of-specialized-investment-funds-sifs-_102986.html
[cat]: https://www.sebi.gov.in/legal/circulars/feb-2026/categorization-and-rationalization-of-mutual-fund-schemes_99983.html
[gold]: https://www.sebi.gov.in/legal/circulars/feb-2026/valuation-of-physical-gold-and-silver-held-by-mutual-fund-schemes_100001.html
[borrowing]: https://www.sebi.gov.in/legal/circulars/mar-2026/borrowing-by-mutual-funds_100329.html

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
uv run python scripts/run_eval.py --cases tests/heldout_cases.jsonl  # held-out set (run once per frozen pipeline version)
uv run python scripts/verify_cases.py --cases tests/heldout_cases.jsonl  # human verification against PDF pages
uv run python scripts/compare_retrieval.py                           # retrieval setups, no LLM calls
uv run pytest -q                                                     # unit tests
```

Results are saved in `eval/results/`.

## Repository layout

```
src/fin_reg_copilot/   config, ingest, rag, metrics, rules, api; agent_*.py (one per framework)
scripts/               eval runners (RAG and agent), case verifier, preflight, comparisons
tests/                 eval cases (main, held-out, agent) and unit tests
eval/results/          every eval run and summary
experiments/crewai/    separate environment for CrewAI (dependency conflicts)
docs/adr/              architecture decision records
```

## Design decisions

| ADR                                                     | Decision                                                                   |
| ------------------------------------------------------- | -------------------------------------------------------------------------- |
| [0001](docs/adr/0001-baseline-stack.md)                 | Baseline stack                                                             |
| [0002](docs/adr/0002-baseline-eval.md)                  | Baseline eval: 61 human-verified cases, LLM judge                          |
| [0003](docs/adr/0003-cross-page-chunking.md)            | Let chunks cross page boundaries                                           |
| [0004](docs/adr/0004-evidence-hit-metric.md)            | Evidence hit metric (stricter than page hit)                               |
| [0005](docs/adr/0005-reranker.md)                       | Cross-encoder reranker                                                     |
| [0006](docs/adr/0006-hybrid-search.md)                  | Hybrid BM25 + vector search                                                |
| [0007](docs/adr/0007-complete-answers-prompt.md)        | Prompt asks for complete answers                                           |
| [0008](docs/adr/0008-heldout-eval.md)                   | Held-out evaluation set                                                    |
| [0009](docs/adr/0009-baseline-agent.md)                 | Framework-free agent baseline and agent eval                               |
| [0010](docs/adr/0010-agent-framework-comparison.md)     | Agent framework comparison: LangGraph chosen                               |
| [0011](docs/adr/0011-corpus-currency-and-tool-fixes.md) | Corpus currency (rescinded circulars) and check_allocation fixes           |
| [0012](docs/adr/0012-current-regulatory-corpus.md)      | Current regulatory corpus: Master Circular in force, eval sets re-sourced  |
| [0013](docs/adr/0013-rescinded-duplicates.md)           | Cap rescinded chunks in the top k (cap 1)                                  |
| [0014](docs/adr/0014-named-document-reserve.md)         | Reserve a top-k place for a document the question names; reranker re-check |
| [0015](docs/adr/0015-cite-in-force-source.md)           | Cite only the in-force source when a rescinded one says the same           |
| [0016](docs/adr/0016-named-document-content-rerank.md)  | Choose the named-document chunk by question content                        |

## Known limitations

- **Tables:** PDF text extraction loses table structure. For case #36 the needed table row is not retrieved,
  so the system answers "I don't know" (graded wrong).
- **Neighbouring chunk:** the needed sentence sits in a chunk ranked below the top 5 (case #28; its answer
  passes now, still at risk).
- **Negative questions:** one question whose answer is not in the documents still gets an answer
  instead of "I don't know" (case #59).
- **Short circulars crowded out:** the 748-page Master Circular can fill most of the top 5, so the answer page
  of a short circular is missed (held-out #115; [ADR-0012](docs/adr/0012-current-regulatory-corpus.md)).
- **Rescinded-source cap:** keeping one rescinded chunk can drop the chunk with a fact that only a rescinded
  circular states (held-out #116; [ADR-0013](docs/adr/0013-rescinded-duplicates.md)).
- **Judge reliability:** the LLM judge errs in both directions. It passed a wrong answer to #107 (17 Dec 2026 run)
  and marked a correct answer to #220 as partial ([ADR-0012](docs/adr/0012-current-regulatory-corpus.md)). It
  grades the answer, not the citation. For allocation questions the rule-based compliance verdict is the
  trusted metric ([ADR-0009](docs/adr/0009-baseline-agent.md)).
- **Evidence hit ignores the source:** a quote counts as found even when it comes from another
  document with the same wording, such as a rescinded circular repeating the Master Circular.
- **Named-document questions:** to pick a chunk inside a named document, the question's topic words
  are removed, which can also remove its subject (cases #40, #64; both pass now, still at risk;
  [ADR-0016](docs/adr/0016-named-document-content-rerank.md)).
- **Agent step limit:** case #212 has used up to 5 LLM calls (3 to 5 since 22 Dec 2026); `MAX_STEPS` is 6.
- **Scale:** small corpus (6 PDFs, 1,718 chunks). Qdrant local mode allows one process at a time.
- **Rate limits:** the Gemini free tier allows 15 requests per minute, so a full eval run takes about 10 minutes.
- **Corpus currency:** 3 of the 6 source PDFs (categorization, gold/silver valuation, borrowing) were
  rescinded from 1 April 2026 by the SEBI Master Circular of 20 March 2026. Retrieval keeps at most
  one rescinded chunk unless the question names that document, and answers cite the in-force source
  when both say the same ([ADR-0011](docs/adr/0011-corpus-currency-and-tool-fixes.md),
  [ADR-0013](docs/adr/0013-rescinded-duplicates.md), [ADR-0015](docs/adr/0015-cite-in-force-source.md)).
- **Unverified amendment:** A May 2026 SEBI circular may have amended Master Circular para 17.4.3; it is not in
  the corpus and has not been checked.

## Agents

The same tool-calling agent is built five ways and compared on one eval
([ADR-0009](docs/adr/0009-baseline-agent.md), [ADR-0010](docs/adr/0010-agent-framework-comparison.md)).
Two tools: `search_circulars` (the RAG pipeline) and `check_allocation` (deterministic SEBI limits with
cited quotes; the LLM never does the compliance arithmetic).

Current LangGraph agent on the 19-case set: 19/19 correct, 13/13 compliance verdicts, 2.05 LLM calls on
average (run `agent_agent_langgraph_20261223-1910`).

**Framework comparison (10–11 Dec 2026).** The table below is a snapshot from the earlier 20-case agent eval
(allocation checks, RAG questions, both, out of scope, and hard cases such as two funds in one question,
fractions in words, a missing input and decimal boundaries). It used the old corpus (5 PDFs, 74 chunks) and an
earlier prompt and tool output; the frameworks have not been compared again on the current version.

| Agent                                 | Correct | Compliance verdicts | Avg LLM calls | Code lines | Extra packages |
| ------------------------------------- | ------- | ------------------- | ------------- | ---------- | -------------- |
| Framework-free (LiteLLM tool calling) | 20/20   | 13/13               | 1.85          | 96\*       | 0              |
| **LangGraph** (explicit state graph)  | 20/20   | 13/13               | 1.90          | 77         | 19             |
| LangChain (`create_agent`)            | 20/20   | 13/13               | 1.90          | 63         | 20             |
| LlamaIndex (`FunctionAgent`)          | 18/20   | 13/13               | 1.90          | 68         | 31             |
| CrewAI (single agent)                 | 20/20   | 13/13               | 2.00          | 72         | 71             |

\* Includes the shared prompt, tool schemas and tool runner used by all versions; 104 lines in v1.0.

**Decision: LangGraph.** The eval cannot separate the frameworks on quality: all scored 18–20 of 20, and
LlamaIndex's two partial grades were short answers with correct compliance verdicts. The choice rests on control
and integration cost: every step of the agent is in our code, which matters for a compliance tool, there are no
dependency conflicts, and it adds the fewest packages of the four frameworks (one fewer than LangChain).
Notable findings:

- Gemini 3.5 Flash-Lite needs its "thought signatures" sent back with tool results. LlamaIndex keeps them; LangChain,
  LangGraph and CrewAI drop them and work only because LiteLLM also embeds them in the tool call id.
- Current CrewAI conflicts with the main stack (openai, pydantic, qdrant-client, mcp), so it runs in a
  separate environment (`experiments/crewai`). Its retrieval was verified identical in Dec 2026 on the old
  74-chunk corpus; that index has not been rebuilt for the current corpus.
- Latency on the free tier varied about 5x with API load for the same code, so it was not used to compare.

```bash
uv run python -m fin_reg_copilot.agent_langgraph "Is a Balanced Hybrid Fund with 50% equity and 50% debt compliant?"
uv run python scripts/run_agent_eval.py --agent fin_reg_copilot.agent_langgraph
```
