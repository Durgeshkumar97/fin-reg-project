"""PDFs -> text -> chunks -> embeddings -> Qdrant.

Run: uv run python -m fin_reg_copilot.ingest
"""
import uuid
from bisect import bisect_right

from fastembed import TextEmbedding
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from fin_reg_copilot import config


def load_pages(pdf_path):
    """Yield (page_number, text) for every page that has text."""
    reader = PdfReader(pdf_path)
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            yield i, text


def chunk_text(text, size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP):
    """Split text into fixed-size character chunks with overlap; return (start_offset, chunk) pairs."""
    chunks, start = [], 0
    while start < len(text):
        chunks.append((start, text[start:start + size]))
        start += size - overlap
    return chunks


def page_at(page_starts, page_numbers, offset):
    """Return the page number whose text contains the given character offset."""
    return page_numbers[bisect_right(page_starts, offset) - 1]


def build_records():
    """Chunk each PDF as one continuous text so chunks can cross page boundaries."""
    records = []
    pdfs = sorted(config.RAW_DIR.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDFs found in {config.RAW_DIR}")
    for pdf in pdfs:
        text, page_starts, page_numbers = "", [], []
        for page_no, page_text in load_pages(pdf):
            page_starts.append(len(text))
            page_numbers.append(page_no)
            text += page_text + "\n"

        for start, chunk in chunk_text(text):
            records.append({
                "text": chunk,
                "source": pdf.name,
                "page": page_at(page_starts, page_numbers, start),
                "page_end": page_at(page_starts, page_numbers, start + len(chunk) - 1),
            })
    return records


def main():
    """Rebuild the Qdrant collection from all PDFs in data/raw."""
    records = build_records()
    print(f"Chunks: {len(records)}")

    embedder = TextEmbedding(config.EMBED_MODEL, cache_dir=str(config.EMBED_CACHE))
    vectors = list(embedder.embed([r["text"] for r in records]))

    client = QdrantClient(path=str(config.QDRANT_PATH))
    if client.collection_exists(config.COLLECTION):
        client.delete_collection(config.COLLECTION)  # Full rebuild avoids duplicate chunks.
    client.create_collection(
        config.COLLECTION,
        vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE),
    )
    client.upsert(
        config.COLLECTION,
        points=[
            PointStruct(id=str(uuid.uuid4()), vector=v.tolist(), payload=r)
            for v, r in zip(vectors, records)
        ],
    )
    print(f"Stored {len(records)} chunks in '{config.COLLECTION}'")


if __name__ == "__main__":
    main()