"""Configuration loading for the MCP Stark Brain server.

All configuration comes from environment variables so each developer can plug
their own PAT and preferences via the IDE `mcp.json` block. Secrets are never
logged or included in `repr`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_REPO = "starkbank/alexandria"
DEFAULT_REF = "master"
DEFAULT_EMBED_MODEL = "BAAI/bge-small-en-v1.5"
DEFAULT_RATE_LIMIT_THRESHOLD = 200
DEFAULT_DEV_BASE_URL = "https://development.api.starkbank.com"
DEFAULT_SANDBOX_BASE_URL = "https://sandbox.api.starkbank.com"

# File extensions considered "documentation" and worth indexing.
DOC_EXTENSIONS = (".md", ".mdx", ".markdown", ".txt", ".rst")


class ConfigError(RuntimeError):
    """Raised when the configuration is invalid (message never contains secrets)."""


def _default_cache_dir() -> Path:
    override = os.environ.get("STARK_BRAIN_CACHE_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_CACHE_HOME", "").strip()
    if base:
        return Path(base).expanduser() / "mcp-stark-brain"
    return Path.home() / ".cache" / "mcp-stark-brain"


@dataclass
class Config:
    """Runtime configuration.

    `github_pat` is stored but intentionally excluded from `repr`/logging.
    """

    github_pat: str | None = field(default=None, repr=False)
    repo: str = DEFAULT_REPO
    ref: str = DEFAULT_REF
    docs_mode: str = "remote"
    docs_path: Path | None = None
    cache_dir: Path = field(default_factory=_default_cache_dir)
    embed_model: str = DEFAULT_EMBED_MODEL
    rate_limit_threshold: int = DEFAULT_RATE_LIMIT_THRESHOLD
    starkbank_private_key_path: Path | None = None
    starkbank_project_id: str | None = None
    starkbank_dev_base_url: str = DEFAULT_DEV_BASE_URL
    starkbank_sandbox_base_url: str = DEFAULT_SANDBOX_BASE_URL

    @property
    def index_dir(self) -> Path:
        return self.cache_dir / "index"

    @property
    def manifest_path(self) -> Path:
        return self.cache_dir / "manifest.json"

    @property
    def has_pat(self) -> bool:
        return bool(self.github_pat)

    @property
    def starkbank_api_configured(self) -> bool:
        """True when Project ID is set and the private-key PEM file exists."""
        return bool(
            self.starkbank_project_id
            and self.starkbank_private_key_path
            and self.starkbank_private_key_path.is_file()
        )

    def validate(self) -> None:
        """Validate the config for the selected docs mode. Never leaks the PAT."""
        if self.docs_mode not in ("remote", "local"):
            raise ConfigError(
                f"STARK_BRAIN_DOCS_MODE must be 'remote' or 'local', got '{self.docs_mode}'."
            )
        if self.docs_mode == "remote" and not self.has_pat:
            raise ConfigError(
                "ALEXANDRIA_GITHUB_PAT is required in remote mode. "
                "Generate a fine-grained PAT (Contents: Read-only) for starkbank/alexandria "
                "and set it in your mcp.json env."
            )
        if self.docs_mode == "local":
            if not self.docs_path:
                raise ConfigError(
                    "STARK_BRAIN_DOCS_PATH is required in local mode "
                    "(point it to your local clone of alexandria)."
                )
            if not self.docs_path.is_dir():
                raise ConfigError(
                    f"STARK_BRAIN_DOCS_PATH does not exist or is not a directory: {self.docs_path}"
                )
        if "/" not in self.repo:
            raise ConfigError(
                f"ALEXANDRIA_REPO must be in 'owner/name' format, got '{self.repo}'."
            )


def load_config() -> Config:
    """Build a `Config` from the process environment."""
    pat = os.environ.get("ALEXANDRIA_GITHUB_PAT", "").strip() or None
    repo = os.environ.get("ALEXANDRIA_REPO", "").strip() or DEFAULT_REPO
    ref = os.environ.get("ALEXANDRIA_REF", "").strip() or DEFAULT_REF
    docs_mode = os.environ.get("STARK_BRAIN_DOCS_MODE", "").strip().lower() or "remote"

    docs_path_raw = os.environ.get("STARK_BRAIN_DOCS_PATH", "").strip()
    docs_path = Path(docs_path_raw).expanduser() if docs_path_raw else None

    embed_model = os.environ.get("STARK_BRAIN_EMBED_MODEL", "").strip() or DEFAULT_EMBED_MODEL

    threshold_raw = os.environ.get("STARK_BRAIN_RATE_LIMIT_THRESHOLD", "").strip()
    try:
        threshold = int(threshold_raw) if threshold_raw else DEFAULT_RATE_LIMIT_THRESHOLD
    except ValueError as exc:
        raise ConfigError(
            "STARK_BRAIN_RATE_LIMIT_THRESHOLD must be an integer."
        ) from exc

    key_path_raw = os.environ.get("STARKBANK_PRIVATE_KEY_PATH", "").strip()
    key_path = Path(key_path_raw).expanduser() if key_path_raw else None
    project_id = os.environ.get("STARKBANK_PROJECT_ID", "").strip() or None
    dev_base = (
        os.environ.get("STARKBANK_DEV_BASE_URL", "").strip() or DEFAULT_DEV_BASE_URL
    )
    sandbox_base = (
        os.environ.get("STARKBANK_SANDBOX_BASE_URL", "").strip()
        or DEFAULT_SANDBOX_BASE_URL
    )

    config = Config(
        github_pat=pat,
        repo=repo,
        ref=ref,
        docs_mode=docs_mode,
        docs_path=docs_path,
        cache_dir=_default_cache_dir(),
        embed_model=embed_model,
        rate_limit_threshold=threshold,
        starkbank_private_key_path=key_path,
        starkbank_project_id=project_id,
        starkbank_dev_base_url=dev_base.rstrip("/"),
        starkbank_sandbox_base_url=sandbox_base.rstrip("/"),
    )
    config.validate()
    return config
