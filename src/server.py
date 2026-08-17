"""MCP Stark Brain (Payments) - FastMCP server entrypoint.

Runs over stdio so it can be plugged directly into the IDE's mcp.json.
"""

from __future__ import annotations

import sys

from fastmcp import FastMCP

from .config import ConfigError, load_config
from .context import ServerContext
from .tools import (
    register_admin_tools,
    register_api_tools,
    register_docs_tools,
    register_gcp_tools,
    register_ticket_tools,
)

INSTRUCTIONS = (
    "Stark Brain helps the Payments team query the alexandria documentation "
    "(architecture patterns, microservice specs, payment flows), call Stark Bank "
    "APIs, and investigate Customer Success tickets against GCP "
    "(Datastore + Cloud Logging).\n\n"
    "Stark Bank API tools default to the development environment "
    "(STARKBANK_DEV_BASE_URL). Use environment='sandbox' ONLY when the user "
    "explicitly asks for sandbox. Production is never allowed.\n\n"
    "GCP tools require an explicit `project` per call and use the developer's "
    "own gcloud ADC identity."
)


def build_server() -> FastMCP:
    config = load_config()
    ctx = ServerContext(config)
    mcp = FastMCP(name="stark-brain", instructions=INSTRUCTIONS)
    register_docs_tools(mcp, ctx)
    register_ticket_tools(mcp, ctx)
    register_gcp_tools(mcp, ctx)
    register_api_tools(mcp, ctx)
    register_admin_tools(mcp, ctx)
    return mcp


def main() -> None:
    try:
        mcp = build_server()
    except ConfigError as exc:
        print(f"[stark-brain] configuration error: {exc}", file=sys.stderr)
        sys.exit(1)
    mcp.run()


if __name__ == "__main__":
    main()
