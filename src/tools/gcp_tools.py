"""GCP tools: project resolution + Datastore/Logging queries (project per call)."""

from __future__ import annotations

from typing import Any

from ..context import ServerContext
from ..gcp import GcpError, query_datastore, query_logs, resolve_project_candidates


def register_gcp_tools(mcp, ctx: ServerContext) -> None:
    @mcp.tool
    def resolve_project(microservice: str) -> dict:
        """Suggest the GCP project(s) associated with a microservice (mined from docs)."""
        ctx.ensure_indexed()
        candidates = resolve_project_candidates(ctx.indexer, microservice, limit=6)
        return {
            "microservice": microservice,
            "candidates": [
                {
                    "project": c.project,
                    "from_doc": c.path,
                    "snippet": c.snippet,
                }
                for c in candidates
            ],
            "note": (
                "Candidates are best-effort from the docs. Confirm before querying; "
                "pass the chosen project explicitly to query_datastore/query_logs."
            ),
        }

    @mcp.tool
    def datastore_query(
        project: str,
        kind: str,
        filters: list[list[Any]] | None = None,
        limit: int = 25,
    ) -> dict:
        """Query Cloud Datastore in the given project (uses your gcloud ADC identity).

        Args:
            project: GCP project id (required, passed per call).
            kind: Datastore kind/entity to query.
            filters: List of [property, operator, value], e.g. [["status", "=", "failed"]].
            limit: Max entities to return (capped at 500).
        """
        parsed = [(f[0], f[1], f[2]) for f in (filters or []) if len(f) == 3]
        try:
            rows = query_datastore(project=project, kind=kind, filters=parsed, limit=limit)
        except GcpError as exc:
            return {"error": str(exc)}
        return {"project": project, "kind": kind, "count": len(rows), "entities": rows}

    @mcp.tool
    def logs_query(
        project: str,
        filter_: str,
        order: str = "desc",
        limit: int = 50,
    ) -> dict:
        """Query Cloud Logging (Log Explorer) in the given project via your ADC identity.

        Args:
            project: GCP project id (required, passed per call).
            filter_: Logging query language filter, e.g.
                'resource.type="cloud_run_revision" AND severity>=ERROR'.
            order: 'desc' (newest first) or 'asc'.
            limit: Max entries to return (capped at 500).
        """
        try:
            entries = query_logs(project=project, filter_=filter_, order=order, limit=limit)
        except GcpError as exc:
            return {"error": str(exc)}
        return {"project": project, "count": len(entries), "entries": entries}
