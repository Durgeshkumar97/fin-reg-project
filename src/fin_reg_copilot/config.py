import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data/raw"
EMBED_CACHE = ROOT / "data" / "models"
# Overridable so a second environment (experiments/crewai) can use its own index copy.
QDRANT_PATH = Path(os.getenv("QDRANT_PATH", ROOT / "data" / "qdrant"))

# all collections will be stored in this collection name
COLLECTION = "fin_docs"

EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")

LLM_MODEL = os.getenv("LLM_MODEL", "")

CHUNK_SIZE = 1000  # characters

CHUNK_OVERLAP = 150

TOP_K = 5


# Reranking: fetch RERANK_CANDIDATES chunks by vector search, re-score them with a
# cross-encoder and keep the best TOP_K. Empty RERANK_MODEL disables reranking.
RERANK_MODEL = os.getenv("RERANK_MODEL", "")
RERANK_CANDIDATES = 20

# ADR-0013: keep at most this many chunks from rescinded sources in the top k; the next
# candidates take the freed places. Default 1 (ADR-0013); RESCINDED_CAP= (empty) means no cap.
_cap = os.getenv("RESCINDED_CAP", "1")
RESCINDED_CAP = int(_cap) if _cap else None

# Keep this many top-k places for chunks of a document the question names by topic and
# month-year (e.g. "categorization ... February 2026"). 0 disables.
NAMED_RESERVE = int(os.getenv("NAMED_RESERVE", "1"))
# Choose the reserved chunks by ranking the named document's chunks against the question
# without its document reference (ADR-0014 follow-up). NAMED_RERANK=0 uses candidate order.
NAMED_RERANK = os.getenv("NAMED_RERANK", "1") == "1"


# Hybrid search: merge vector search with BM25 keyword search (Reciprocal Rank Fusion).
HYBRID = os.getenv("HYBRID", "0") == "1"
RRF_K = 60  # Standard RRF constant; larger values flatten the rank weights.