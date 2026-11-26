from pathlib import Path
import chromadb
from chromadb.utils import embedding_functions

BASE_DIR = Path(__file__).resolve().parent.parent
POLICY_PATH = BASE_DIR / "data" / "refund_policy.md"
CHROMA_DIR = BASE_DIR / ".chroma_policy"


def _load_policy_chunks() -> list[dict]:
    if not POLICY_PATH.exists():
        raise FileNotFoundError(f"Policy file not found: {POLICY_PATH}")

    raw_text = POLICY_PATH.read_text(encoding="utf-8").strip()
    parts = [p.strip() for p in raw_text.split("\n## ") if p.strip()]

    chunks: list[dict] = []
    for idx, part in enumerate(parts):
        section_text = part if idx == 0 else f"## {part}"
        first_line = section_text.splitlines()[0].lstrip("#").strip()
        chunks.append(
            {
                "id": f"policy_chunk_{idx}",
                "section": first_line,
                "content": section_text,
            }
        )
    return chunks


def _get_collection():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    embedding_fn = embedding_functions.DefaultEmbeddingFunction()
    collection = client.get_or_create_collection(
        name="supportpulse_refund_policy",
        embedding_function=embedding_fn,
    )

    if collection.count() == 0:
        chunks = _load_policy_chunks()
        collection.add(
            ids=[c["id"] for c in chunks],
            documents=[c["content"] for c in chunks],
            metadatas=[
                {"section": c["section"], "source": "refund_policy.md"}
                for c in chunks
            ],
        )

    return collection


def query_policy_chunks(query: str, n_results: int = 2) -> list[dict]:
    collection = _get_collection()
    results = collection.query(query_texts=[query], n_results=n_results)

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]

    citations: list[dict] = []
    for doc, meta in zip(documents, metadatas):
        citations.append(
            {
                "source": meta.get("source", "refund_policy.md"),
                "section": meta.get("section", "General Policy"),
                "excerpt": doc,
            }
        )
    return citations