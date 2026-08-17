"""Shared server context wiring config, GitHub client and the RAG indexer."""

from __future__ import annotations

import threading
from pathlib import Path

from .config import Config
from .github_client import GitHubDocsClient
from .indexer import DocIndexer


class ServerContext:
    """Holds long-lived resources and guards lazy indexing."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.client = GitHubDocsClient(config)
        self.indexer = DocIndexer(config)
        self._lock = threading.Lock()
        self._indexed = False

    def ensure_indexed(self) -> None:
        """Build the index on first use if it is empty."""
        if self._indexed:
            return
        with self._lock:
            if self._indexed:
                return
            if self.indexer.is_empty():
                docs = self.client.fetch_docs()
                self.indexer.reindex(docs)
            self._indexed = True

    def refresh(self) -> dict:
        """Force a re-fetch + incremental reindex; report rate limit."""
        with self._lock:
            docs = self.client.fetch_docs()
            stats = self.indexer.reindex(docs)
            self._indexed = True
        warning = self.client.rate_limit_warning()
        return {
            "added": stats.added,
            "updated": stats.updated,
            "removed": stats.removed,
            "total_files": stats.total_files,
            "total_chunks": stats.total_chunks,
            "mode": self.config.docs_mode,
            "rate_limit_warning": warning,
        }

    def set_source(self, mode: str, path: str | None) -> None:
        """Switch docs source between remote and local at runtime."""
        mode = mode.strip().lower()
        if mode not in ("remote", "local"):
            raise ValueError("mode must be 'remote' or 'local'.")
        self.config.docs_mode = mode
        self.config.docs_path = Path(path).expanduser() if path else None
        self.config.validate()
        # Rebuild client so it picks up the new mode/path; force reindex next use.
        self.client = GitHubDocsClient(self.config)
        self._indexed = False
