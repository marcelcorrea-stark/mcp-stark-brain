"""Customer Success ticket investigation tools."""

from __future__ import annotations

from ..context import ServerContext
from ..gcp import resolve_project_candidates


def register_ticket_tools(mcp, ctx: ServerContext) -> None:
    @mcp.tool
    def analyze_ticket(description: str) -> dict:
        """Triage a Customer Success ticket.

        Combines RAG over the docs (runbooks, specs, flows) with suggestions for
        the GCP project to inspect and candidate Datastore/Logging queries. The LLM
        is expected to then call `query_datastore` / `query_logs` with an explicit
        `project`.
        """
        ctx.ensure_indexed()

        context_hits = ctx.indexer.search(query=description, limit=6)
        context = [
            {
                "path": h.path,
                "score": h.score,
                "text": h.text,
            }
            for h in context_hits
        ]

        # Suggest projects from the most relevant docs.
        suggested_projects: list[dict] = []
        seen: set[str] = set()
        for hit in context_hits[:3]:
            top_term = hit.path.split("/")[0]
            for candidate in resolve_project_candidates(ctx.indexer, top_term, limit=3):
                if candidate.project in seen:
                    continue
                seen.add(candidate.project)
                suggested_projects.append(
                    {
                        "project": candidate.project,
                        "from_doc": candidate.path,
                        "snippet": candidate.snippet,
                    }
                )

        suggested_queries = {
            "datastore": {
                "hint": "Look up the affected entity by id/status.",
                "example": {
                    "project": "<suggested-project>",
                    "kind": "<Kind from the spec>",
                    "filters": [["status", "=", "failed"]],
                    "limit": 25,
                },
            },
            "logs": {
                "hint": "Find recent errors for the affected resource/time window.",
                "example": {
                    "project": "<suggested-project>",
                    "filter_": 'severity>=ERROR AND timestamp>="2026-01-01T00:00:00Z"',
                    "order": "desc",
                    "limit": 50,
                },
            },
        }

        return {
            "ticket": description,
            "context": context,
            "suggested_projects": suggested_projects,
            "suggested_queries": suggested_queries,
            "next_step": (
                "Pick a project, then call query_datastore/query_logs with that "
                "project to confirm the hypothesis. For live payment entities, "
                "prefer Stark Bank API tools (default environment=dev)."
            ),
        }
