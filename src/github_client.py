"""Fetch alexandria documentation.

Two modes:
- remote: download the repo tarball via the GitHub API (a single request for the
  whole content, plus a cheap /rate_limit probe). No local git clone is kept.
- local: read from a directory the developer cloned manually (zero API usage).

The PAT is only ever sent in the Authorization header and is never logged.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
from dataclasses import dataclass

import httpx

from .config import DOC_EXTENSIONS, Config

GITHUB_API = "https://api.github.com"
USER_AGENT = "mcp-stark-brain/0.1"
MAX_FILE_BYTES = 1_500_000  # skip anything larger than ~1.5 MB


@dataclass(frozen=True)
class DocFile:
    path: str  # repo-relative, forward slashes
    text: str
    content_hash: str


@dataclass(frozen=True)
class RateLimit:
    limit: int
    remaining: int
    reset_epoch: int


class GitHubError(RuntimeError):
    """Network/auth error talking to GitHub (never contains the PAT)."""


# GitHub returns 404 (not 403) for private resources a token cannot see, to avoid
# leaking their existence. For fine-grained PATs this is most commonly caused by
# the token still being "Pending" org-admin approval - not a wrong repo/ref.
_PRIVATE_REPO_404_HELP = (
    "GitHub returned 404 for '{owner_repo}@{ref}'. For private repos, GitHub uses "
    "404 (not 403) both when the resource truly doesn't exist AND when your token "
    "simply cannot see it, so this is very likely a token/access issue rather than "
    "a wrong repo or ref.\n"
    "Most likely cause: fine-grained PATs against an organization can require "
    "admin approval before they can access anything private. Check "
    "https://github.com/settings/personal-access-tokens - if your token shows "
    "'Pending', ask a starkbank org owner to approve it under the org's "
    "Settings -> Personal access tokens -> Pending requests.\n"
    "Other things to check: the token's 'Resource owner' is set to 'starkbank' "
    "(not your personal account), and 'starkbank/alexandria' is selected under "
    "repository access.\n"
    "Workaround: classic PATs (Settings -> Developer settings -> Personal access "
    "tokens -> Tokens (classic), 'repo' scope) are not subject to this org-approval "
    "step. If the org enforces SSO, click 'Configure SSO' next to the new classic "
    "token and authorize it for 'starkbank', or it will 404 the same way.\n"
    "Run the diagnose_github_access tool for a live check against your token."
)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _is_doc(path: str) -> bool:
    return path.lower().endswith(DOC_EXTENSIONS)


class GitHubDocsClient:
    def __init__(self, config: Config) -> None:
        self._config = config

    # --- public API -----------------------------------------------------

    def fetch_docs(self) -> list[DocFile]:
        if self._config.docs_mode == "local":
            return self._read_local()
        return self._fetch_remote_tarball()

    def get_rate_limit(self) -> RateLimit | None:
        """Cheap probe of remaining GitHub API budget (does not count against it).

        Returns None in local mode or if the probe fails.
        """
        if self._config.docs_mode == "local" or not self._config.has_pat:
            return None
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{GITHUB_API}/rate_limit",
                    headers=self._headers(),
                )
                resp.raise_for_status()
                core = resp.json().get("resources", {}).get("core", {})
                return RateLimit(
                    limit=int(core.get("limit", 0)),
                    remaining=int(core.get("remaining", 0)),
                    reset_epoch=int(core.get("reset", 0)),
                )
        except (httpx.HTTPError, ValueError, KeyError):
            return None

    def rate_limit_warning(self) -> str | None:
        """Return a message suggesting local mode when the budget runs low."""
        rl = self.get_rate_limit()
        if rl is None:
            return None
        if rl.remaining <= self._config.rate_limit_threshold:
            return (
                f"GitHub rate limit is low ({rl.remaining}/{rl.limit} remaining). "
                "Consider cloning alexandria locally and switching to local mode via "
                "set_docs_source(mode='local', path='<your-clone>')."
            )
        return None

    def diagnose_access(self) -> dict:
        """Live check of whether the configured PAT can see the configured repo.

        Cheap: a single metadata request to /repos/{owner}/{repo} (no content
        download). Returns a structured, human-readable diagnosis - never the PAT.
        """
        owner_repo = self._config.repo
        if self._config.docs_mode == "local":
            return {
                "mode": "local",
                "ok": self._config.docs_path is not None and self._config.docs_path.is_dir(),
                "message": f"Local mode: reading from {self._config.docs_path}.",
            }
        if not self._config.has_pat:
            return {
                "mode": "remote",
                "ok": False,
                "message": "ALEXANDRIA_GITHUB_PAT is not set.",
            }
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(f"{GITHUB_API}/repos/{owner_repo}", headers=self._headers())
        except httpx.HTTPError as exc:
            return {
                "mode": "remote",
                "ok": False,
                "message": f"Network error reaching GitHub: {type(exc).__name__}",
            }

        if resp.status_code == 200:
            data = resp.json()
            default_branch = data.get("default_branch")
            message = "Token can see the repo."
            if default_branch and default_branch != self._config.ref:
                message += (
                    f" Heads up: its default branch is '{default_branch}', "
                    f"but ALEXANDRIA_REF is '{self._config.ref}'."
                )
            return {
                "mode": "remote",
                "ok": True,
                "repo": owner_repo,
                "private": data.get("private"),
                "default_branch": default_branch,
                "configured_ref": self._config.ref,
                "message": message,
            }
        if resp.status_code == 401:
            return {
                "mode": "remote",
                "ok": False,
                "status_code": 401,
                "message": "Token rejected (invalid/expired). Regenerate your PAT.",
            }
        if resp.status_code == 404:
            return {
                "mode": "remote",
                "ok": False,
                "status_code": 404,
                "message": _PRIVATE_REPO_404_HELP.format(
                    owner_repo=owner_repo, ref=self._config.ref
                ),
            }
        return {
            "mode": "remote",
            "ok": False,
            "status_code": resp.status_code,
            "message": f"Unexpected GitHub response ({resp.status_code}): {resp.text[:300]}",
        }

    # --- remote ---------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._config.github_pat:
            headers["Authorization"] = f"Bearer {self._config.github_pat}"
        return headers

    def _fetch_remote_tarball(self) -> list[DocFile]:
        owner_repo = self._config.repo
        ref = self._config.ref
        url = f"{GITHUB_API}/repos/{owner_repo}/tarball/{ref}"
        try:
            with httpx.Client(timeout=120.0, follow_redirects=True) as client:
                resp = client.get(url, headers=self._headers())
                if resp.status_code == 401:
                    raise GitHubError(
                        "GitHub authentication failed (401). Check that your "
                        "ALEXANDRIA_GITHUB_PAT is valid and not expired."
                    )
                if resp.status_code == 403:
                    raise GitHubError(
                        "GitHub returned 403 (forbidden or rate limited). Verify PAT "
                        "permissions (Contents: Read-only on alexandria) or switch to local mode."
                    )
                if resp.status_code == 404:
                    raise GitHubError(
                        _PRIVATE_REPO_404_HELP.format(owner_repo=owner_repo, ref=ref)
                    )
                resp.raise_for_status()
                return self._extract_tarball(resp.content)
        except httpx.HTTPError as exc:
            raise GitHubError(f"Failed to download docs from GitHub: {type(exc).__name__}") from exc

    def _extract_tarball(self, blob: bytes) -> list[DocFile]:
        docs: list[DocFile] = []
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                # tarball paths look like "starkbank-alexandria-<sha>/path/to/file"
                rel = member.name.split("/", 1)
                if len(rel) != 2:
                    continue
                path = rel[1]
                if not _is_doc(path) or member.size > MAX_FILE_BYTES:
                    continue
                extracted = tar.extractfile(member)
                if extracted is None:
                    continue
                raw = extracted.read()
                text = raw.decode("utf-8", "replace")
                docs.append(DocFile(path=path, text=text, content_hash=_hash(text)))
        return docs

    # --- local ----------------------------------------------------------

    def _read_local(self) -> list[DocFile]:
        root = self._config.docs_path
        assert root is not None  # guaranteed by Config.validate in local mode
        docs: list[DocFile] = []
        for file in root.rglob("*"):
            if not file.is_file() or ".git" in file.parts:
                continue
            if not _is_doc(file.name):
                continue
            try:
                if file.stat().st_size > MAX_FILE_BYTES:
                    continue
                text = file.read_text("utf-8", "replace")
            except OSError:
                continue
            rel = file.relative_to(root).as_posix()
            docs.append(DocFile(path=rel, text=text, content_hash=_hash(text)))
        return docs
