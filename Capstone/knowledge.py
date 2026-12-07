"""knowledge.py - RAG over the practice handbook (data/handbook/*.md), stored in Chroma.

Each "## " section of each handbook document becomes one chunk, labeled with the document's
title and the section heading, so every answer can cite where it came from. The database lives
in Capstone/chroma-db (kept out of Git) and is rebuilt automatically whenever a handbook file
changes. Chroma's built-in embedding model turns each chunk into a vector; search() returns the
closest chunks to a question.

Run on its own to rebuild the index and try a search:
    .venv\\Scripts\\python.exe capstone\\knowledge.py "Do you take insurance for massage?"
"""

import contextlib
import hashlib
import re
import sys
from pathlib import Path

import chromadb
from chromadb.config import Settings

CAPSTONE = Path(__file__).resolve().parent
HANDBOOK = CAPSTONE / "data" / "handbook"
DB_DIR = CAPSTONE / "chroma-db"
COLLECTION = "handbook"
CHUNKER_VERSION = "md-sections-v1"   # change to force a rebuild when the chunking changes
TOP_K = 4

_collection = None


def chunk_markdown(path: Path) -> list[dict]:
    """One chunk per '## ' section, labeled 'Document title | Section'."""
    text = path.read_text(encoding="utf-8")
    title_match = re.search(r"^# (.+)$", text, re.M)
    title = title_match.group(1).strip() if title_match else path.stem
    chunks = []
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        heading, _, body = part.partition("\n")
        body = body.strip()
        if body:
            chunks.append({"text": f"{title} | {heading.strip()}\n{body}", "source": path.name,
                           "section": heading.strip()})
    return chunks


def _fingerprint() -> str:
    h = hashlib.sha256(CHUNKER_VERSION.encode())
    for path in sorted(HANDBOOK.glob("*.md")):
        h.update(path.name.encode())
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def get_collection(rebuild: bool = False):
    """Open the handbook index, building it if it is missing, out of date, or rebuild=True."""
    global _collection
    if _collection is not None and not rebuild:
        return _collection
    with contextlib.redirect_stdout(sys.stderr):  # keep library chatter off stdout
        client = chromadb.PersistentClient(path=str(DB_DIR), settings=Settings(anonymized_telemetry=False))
        fingerprint = _fingerprint()
        try:
            existing = client.get_collection(COLLECTION)
        except Exception:
            existing = None
        if existing is not None and not rebuild and (existing.metadata or {}).get("fingerprint") == fingerprint:
            _collection = existing
            return _collection
        if existing is not None:
            client.delete_collection(COLLECTION)
        chunks = [c for path in sorted(HANDBOOK.glob("*.md")) for c in chunk_markdown(path)]
        collection = client.create_collection(COLLECTION, metadata={"fingerprint": fingerprint},
                                              configuration={"hnsw": {"space": "cosine"}})
        collection.add(ids=[f"{c['source']}#{i}" for i, c in enumerate(chunks)],
                       documents=[c["text"] for c in chunks],
                       metadatas=[{"source": c["source"], "section": c["section"]} for c in chunks])
        print(f"Built handbook index: {len(chunks)} sections from "
              f"{len({c['source'] for c in chunks})} documents", file=sys.stderr)
        _collection = collection
        return _collection


def search(query: str, k: int = TOP_K) -> list[dict]:
    """The k handbook sections closest to the query, best first, each with its source file."""
    collection = get_collection()
    with contextlib.redirect_stdout(sys.stderr):
        result = collection.query(query_texts=[query], n_results=min(k, collection.count()))
    return [{"source": meta["source"], "section": meta["section"], "similarity": round(1 - dist, 3), "text": doc}
            for doc, meta, dist in zip(result["documents"][0], result["metadatas"][0], result["distances"][0])]


if __name__ == "__main__":
    get_collection(rebuild=True)
    for hit in search(" ".join(sys.argv[1:]) or "When are you open on Fridays?"):
        print(f"[{hit['similarity']}] {hit['source']} | {hit['section']}")
