"""RAG indexing over the alexandria docs.

Content is chunked, embedded locally with fastembed (ONNX, no external API), and
stored in a persistent chromadb collection. Re-indexing is incremental: only
files whose content hash changed are re-embedded.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from .config import Config
from .github_client import DocFile

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
COLLECTION_NAME = "alexandria_docs"


@dataclass
class SearchResult:
    path: str
    text: str
    score: float


@dataclass
class ReindexStats:
    added: int
    updated: int
    removed: int
    total_files: int
    total_chunks: int


def _chunk_text(text: str) -> list[str]:
    """Split text into overlapping chunks, trying to respect paragraph breaks."""
    text = text.strip()
    if not text:
        return []
    paragraphs = re.split(r"\n\s*\n", text)
    chunks: list[str] = []
    buffer = ""
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(buffer) + len(para) + 2 <= CHUNK_SIZE:
            buffer = f"{buffer}\n\n{para}" if buffer else para
            continue
        if buffer:
            chunks.append(buffer)
        if len(para) <= CHUNK_SIZE:
            buffer = para
        else:
            # Hard-split very long paragraphs with overlap.
            start = 0
            while start < len(para):
                chunks.append(para[start : start + CHUNK_SIZE])
                start += CHUNK_SIZE - CHUNK_OVERLAP
            buffer = ""
    if buffer:
        chunks.append(buffer)
    return chunks


class DocIndexer:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._embedder = None
        self._collection = None
        config.index_dir.mkdir(parents=True, exist_ok=True)

    # --- lazy resources -------------------------------------------------

    def _get_embedder(self):
        if self._embedder is None:
            from fastembed import TextEmbedding

            self._embedder = TextEmbedding(
                model_name=self._config.embed_model,
                cache_dir=str(self._config.cache_dir / "models"),
            )
        return self._embedder

    def _get_collection(self):
        if self._collection is None:
            import chromadb
            from chromadb.config import Settings

            client = chromadb.PersistentClient(
                path=str(self._config.index_dir),
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def _embed(self, texts: list[str]) -> list[list[float]]:
        embedder = self._get_embedder()
        return [vector.tolist() for vector in embedder.embed(texts)]

    def _embed_query(self, query: str) -> list[float]:
        text = query
        if "bge" in self._config.embed_model.lower():
            text = f"Represent this sentence for searching relevant passages: {query}"
        return self._embed([text])[0]

    # --- manifest -------------------------------------------------------

    def _load_manifest(self) -> dict[str, str]:
        path = self._config.manifest_path
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text("utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_manifest(self, manifest: dict[str, str]) -> None:
        self._config.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self._config.manifest_path.write_text(json.dumps(manifest, indent=2), "utf-8")

    # --- public API -----------------------------------------------------

    def is_empty(self) -> bool:
        try:
            return self._get_collection().count() == 0
        except Exception:
            return True

    def reindex(
        self,
        docs: list[DocFile],
        progress: Callable[[str], None] | None = None,
    ) -> ReindexStats:
        """Incrementally sync the index with the given docs (by content hash)."""
        collection = self._get_collection()
        manifest = self._load_manifest()
        new_manifest: dict[str, str] = {}
        incoming = {doc.path: doc for doc in docs}

        added = updated = 0
        total_chunks = 0

        for path, doc in incoming.items():
            new_manifest[path] = doc.content_hash
            previous = manifest.get(path)
            if previous == doc.content_hash:
                continue  # unchanged
            if previous is not None:
                collection.delete(where={"path": path})
                updated += 1
            else:
                added += 1

            chunks = _chunk_text(doc.text)
            if not chunks:
                continue
            embeddings = self._embed(chunks)
            ids = [f"{path}::{i}" for i in range(len(chunks))]
            metadatas = [{"path": path, "chunk": i} for i in range(len(chunks))]
            collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=chunks,
                metadatas=metadatas,
            )
            total_chunks += len(chunks)
            if progress:
                progress(f"indexed {path} ({len(chunks)} chunks)")

        removed = 0
        for path in manifest:
            if path not in incoming:
                collection.delete(where={"path": path})
                removed += 1

        self._save_manifest(new_manifest)
        return ReindexStats(
            added=added,
            updated=updated,
            removed=removed,
            total_files=len(incoming),
            total_chunks=total_chunks,
        )

    def search(self, query: str, limit: int = 5) -> list[SearchResult]:
        """Semantic search over the indexed alexandria docs."""
        collection = self._get_collection()
        if collection.count() == 0:
            return []

        result = collection.query(
            query_embeddings=[self._embed_query(query)],
            n_results=max(1, limit),
            include=["documents", "metadatas", "distances"],
        )

        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        results: list[SearchResult] = []
        for doc, meta, dist in zip(docs, metas, dists, strict=False):
            results.append(
                SearchResult(
                    path=str(meta.get("path", "")),
                    text=doc,
                    score=round(1.0 - float(dist), 4),  # cosine distance -> similarity
                )
            )
        return results

    def indexed_paths(self) -> list[str]:
        return sorted(self._load_manifest().keys())
