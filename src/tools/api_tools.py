"""Stark Bank API tools (development default; sandbox only when asked)."""

from __future__ import annotations

from typing import Any

from ..context import ServerContext
from ..starkbank_api import StarkBankApiClient, StarkBankApiError


def _client(ctx: ServerContext) -> StarkBankApiClient:
    return StarkBankApiClient(ctx.config)


def _call(
    ctx: ServerContext,
    method: str,
    path: str,
    *,
    query: dict[str, Any] | None = None,
    body: Any | None = None,
    environment: str = "dev",
) -> dict:
    try:
        return _client(ctx).request(
            method, path, query=query, body=body, environment=environment
        )
    except StarkBankApiError as exc:
        return {"ok": False, "error": str(exc), "environment": environment}


def register_api_tools(mcp, ctx: ServerContext) -> None:
    @mcp.tool
    def api_request(
        method: str,
        path: str,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | list[Any] | None = None,
        environment: str = "dev",
    ) -> dict:
        """Signed Stark Bank API call (ECDSA). Defaults to development.

        Args:
            method: HTTP method (GET, POST, PATCH, PUT, DELETE).
            path: API path starting with /v2/ (e.g. /v2/transfer).
            query: Optional query-string parameters.
            body: Optional JSON body for mutating methods.
            environment: 'dev' (default) or 'sandbox'. Use sandbox ONLY when the
                user explicitly asks for sandbox. Production is never allowed.

        Credentials: STARKBANK_PRIVATE_KEY_PATH + STARKBANK_PROJECT_ID.
        """
        return _call(
            ctx, method, path, query=query, body=body, environment=environment
        )

    @mcp.tool
    def get_balance(environment: str = "dev") -> dict:
        """Get the workspace balance (GET /v2/balance). Defaults to development."""
        return _call(ctx, "GET", "/v2/balance", environment=environment)

    @mcp.tool
    def get_transfer(transfer_id: str, environment: str = "dev") -> dict:
        """Get a transfer by id (GET /v2/transfer/{id}). Defaults to development."""
        return _call(
            ctx, "GET", f"/v2/transfer/{transfer_id}", environment=environment
        )

    @mcp.tool
    def query_transfers(
        limit: int = 100,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        tags: list[str] | None = None,
        environment: str = "dev",
    ) -> dict:
        """List transfers (GET /v2/transfer). Defaults to development."""
        query: dict[str, Any] = {
            "limit": limit,
            "status": status,
            "after": after,
            "before": before,
        }
        if tags:
            query["tags"] = tags
        return _call(ctx, "GET", "/v2/transfer", query=query, environment=environment)

    @mcp.tool
    def get_invoice(invoice_id: str, environment: str = "dev") -> dict:
        """Get an invoice by id (GET /v2/invoice/{id}). Defaults to development."""
        return _call(
            ctx, "GET", f"/v2/invoice/{invoice_id}", environment=environment
        )

    @mcp.tool
    def query_invoices(
        limit: int = 100,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        tags: list[str] | None = None,
        environment: str = "dev",
    ) -> dict:
        """List invoices (GET /v2/invoice). Defaults to development."""
        query: dict[str, Any] = {
            "limit": limit,
            "status": status,
            "after": after,
            "before": before,
        }
        if tags:
            query["tags"] = tags
        return _call(ctx, "GET", "/v2/invoice", query=query, environment=environment)

    @mcp.tool
    def get_transaction(transaction_id: str, environment: str = "dev") -> dict:
        """Get a transaction by id (GET /v2/transaction/{id}). Defaults to development."""
        return _call(
            ctx, "GET", f"/v2/transaction/{transaction_id}", environment=environment
        )

    @mcp.tool
    def query_transactions(
        limit: int = 100,
        after: str | None = None,
        before: str | None = None,
        tags: list[str] | None = None,
        external_ids: list[str] | None = None,
        environment: str = "dev",
    ) -> dict:
        """List transactions (GET /v2/transaction). Defaults to development."""
        query: dict[str, Any] = {
            "limit": limit,
            "after": after,
            "before": before,
        }
        if tags:
            query["tags"] = tags
        if external_ids:
            query["externalIds"] = external_ids
        return _call(
            ctx, "GET", "/v2/transaction", query=query, environment=environment
        )

    @mcp.tool
    def get_deposit(deposit_id: str, environment: str = "dev") -> dict:
        """Get a deposit by id (GET /v2/deposit/{id}). Defaults to development."""
        return _call(
            ctx, "GET", f"/v2/deposit/{deposit_id}", environment=environment
        )

    @mcp.tool
    def query_deposits(
        limit: int = 100,
        status: str | None = None,
        after: str | None = None,
        before: str | None = None,
        tags: list[str] | None = None,
        environment: str = "dev",
    ) -> dict:
        """List deposits (GET /v2/deposit). Defaults to development."""
        query: dict[str, Any] = {
            "limit": limit,
            "status": status,
            "after": after,
            "before": before,
        }
        if tags:
            query["tags"] = tags
        return _call(ctx, "GET", "/v2/deposit", query=query, environment=environment)
