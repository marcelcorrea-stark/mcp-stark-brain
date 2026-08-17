"""Documentation tools (RAG over alexandria)."""

from __future__ import annotations

from collections import Counter

from ..context import ServerContext


def _format_hits(hits) -> list[dict]:
    return [
        {
            "path": h.path,
            "score": h.score,
            "text": h.text,
        }
        for h in hits
    ]


def register_docs_tools(mcp, ctx: ServerContext) -> None:
    @mcp.tool
    def search_docs(query: str, limit: int = 5) -> dict:
        """Semantic search over the alexandria documentation.

        Args:
            query: Natural-language question or keywords.
            limit: Max number of chunks to return.
        """
        ctx.ensure_indexed()
        hits = ctx.indexer.search(query=query, limit=limit)
        return {"query": query, "results": _format_hits(hits)}

    @mcp.tool
    def list_microservices() -> dict:
        """List microservices inferred from the documentation structure.

        Best-effort: derived from doc paths under alexandria.
        """
        ctx.ensure_indexed()
        paths = ctx.indexer.indexed_paths()
        counter: Counter[str] = Counter()
        for path in paths:
            segments = path.split("/")
            for depth in (1, 2):
                if len(segments) > depth:
                    name = "/".join(segments[:depth])
                    counter[name] += 1
        services = [
            {"name": name, "doc_count": count}
            for name, count in counter.most_common()
            if count >= 2
        ]
        return {"services": services, "total_indexed_files": len(paths)}

    @mcp.tool
    def get_microservice_spec(name: str) -> dict:
        """Fetch the specification, objective and responsibilities of a microservice."""
        ctx.ensure_indexed()
        query = f"{name} microservice specification objective responsibility overview"
        hits = ctx.indexer.search(query=query, limit=6)
        return {"microservice": name, "results": _format_hits(hits)}

    @mcp.tool
    def get_architecture_pattern() -> dict:
        """Describe the architectural pattern used by the Python microservices."""
        ctx.ensure_indexed()
        query = (
            "architecture pattern python microservices structure layers "
            "conventions design standards"
        )
        hits = ctx.indexer.search(query=query, limit=6)
        return {"results": _format_hits(hits)}

    @mcp.tool
    def get_payment_flow(flow_name: str) -> dict:
        """Describe a payment processing flow (e.g. pix, boleto, transfer)."""
        ctx.ensure_indexed()
        query = f"payment processing flow {flow_name} steps states transitions"
        hits = ctx.indexer.search(query=query, limit=6)
        return {"flow": flow_name, "results": _format_hits(hits)}
