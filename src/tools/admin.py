"""Admin tools: docs source switching and reindexing."""

from __future__ import annotations

from ..context import ServerContext


def register_admin_tools(mcp, ctx: ServerContext) -> None:
    @mcp.tool
    def refresh_docs() -> dict:
        """Re-fetch the docs (remote tarball or local path) and reindex incrementally.

        Reports how many files changed and warns if the GitHub rate limit is low.
        """
        return ctx.refresh()

    @mcp.tool
    def set_docs_source(mode: str, path: str | None = None) -> dict:
        """Switch the documentation source at runtime.

        Args:
            mode: 'remote' (GitHub API via PAT) or 'local' (a directory you cloned).
            path: Required when mode='local'; path to your local alexandria clone.

        The next docs operation will rebuild the index from the new source.
        """
        try:
            ctx.set_source(mode=mode, path=path)
        except Exception as exc:
            return {"error": str(exc)}
        return {
            "mode": ctx.config.docs_mode,
            "path": str(ctx.config.docs_path) if ctx.config.docs_path else None,
            "note": "Source updated. Run refresh_docs (or any docs tool) to reindex.",
        }

    @mcp.tool
    def diagnose_github_access() -> dict:
        """Check whether your PAT can actually see the configured alexandria repo.

        Use this when refresh_docs/search fails with a 404 - for private repos
        GitHub returns 404 both when the resource doesn't exist and when your
        token simply cannot see it (e.g. a fine-grained PAT still pending org
        admin approval), so this makes it possible to tell those apart.
        """
        return ctx.client.diagnose_access()

    @mcp.tool
    def status() -> dict:
        """Report current source mode, indexed file count, rate limit and API config."""
        rl = ctx.client.get_rate_limit()
        key_path = ctx.config.starkbank_private_key_path
        return {
            "docs_mode": ctx.config.docs_mode,
            "docs_path": str(ctx.config.docs_path) if ctx.config.docs_path else None,
            "repo": ctx.config.repo,
            "ref": ctx.config.ref,
            "indexed_files": len(ctx.indexer.indexed_paths()),
            "embed_model": ctx.config.embed_model,
            "rate_limit": (
                {"limit": rl.limit, "remaining": rl.remaining} if rl else None
            ),
            "starkbank_api_configured": ctx.config.starkbank_api_configured,
            "starkbank_project_id_set": bool(ctx.config.starkbank_project_id),
            "starkbank_private_key_path_set": bool(key_path),
            "starkbank_dev_base_url": ctx.config.starkbank_dev_base_url,
            "starkbank_sandbox_base_url": ctx.config.starkbank_sandbox_base_url,
        }
