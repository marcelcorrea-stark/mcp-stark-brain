"""Signed HTTP client for Stark Bank APIs (development / sandbox only).

Uses ECDSA secp256k1 (starkbank-ecdsa / ellipticcurve) + httpx. The official
SDK only knows sandbox/production hosts, so we sign requests ourselves and hit
custom base URLs from config.

Auth headers (see https://docs.starkbank.com/api#authentication):
  Access-Id: project/<project_id>
  Access-Time: unix timestamp
  Access-Signature: base64(ECDSA-SHA256 over "Access-Id:Access-Time:body")
"""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import Config

ALLOWED_ENVIRONMENTS = frozenset({"dev", "sandbox"})


class StarkBankApiError(RuntimeError):
    """User-facing API error (never includes private-key material)."""


def _is_forbidden_production_host(base_url: str) -> bool:
    """True for production api.starkbank.com (not development.* / sandbox.*)."""
    host = (urlparse(base_url).hostname or "").lower()
    if host == "api.starkbank.com":
        return True
    # Reject any host that ends with api.starkbank.com but isn't a known env.
    if host.endswith("api.starkbank.com") and host not in {
        "development.api.starkbank.com",
        "sandbox.api.starkbank.com",
    }:
        return True
    return False


class StarkBankApiClient:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._private_key = None

    def ensure_configured(self) -> None:
        if not self._config.starkbank_project_id:
            raise StarkBankApiError(
                "STARKBANK_PROJECT_ID is not set. Add your Project ID from Web Banking "
                "Integrations to the MCP env."
            )
        path = self._config.starkbank_private_key_path
        if not path:
            raise StarkBankApiError(
                "STARKBANK_PRIVATE_KEY_PATH is not set. Point it to your ECDSA "
                "private-key PEM file (e.g. ~/.config/mcp-stark-brain/privateKey.pem)."
            )
        if not path.is_file():
            raise StarkBankApiError(
                f"STARKBANK_PRIVATE_KEY_PATH does not exist or is not a file: {path}"
            )

    def _load_private_key(self):
        if self._private_key is not None:
            return self._private_key
        self.ensure_configured()
        from ellipticcurve.privateKey import PrivateKey

        path = self._config.starkbank_private_key_path
        assert path is not None
        try:
            pem = path.read_text("utf-8")
            self._private_key = PrivateKey.fromPem(pem)
        except Exception as exc:
            # Never echo PEM contents.
            raise StarkBankApiError(
                "Failed to load ECDSA private key from STARKBANK_PRIVATE_KEY_PATH. "
                "Confirm the file is a valid secp256k1 PEM."
            ) from exc
        return self._private_key

    def base_url(self, environment: str = "dev") -> str:
        env = (environment or "dev").strip().lower()
        if env not in ALLOWED_ENVIRONMENTS:
            raise StarkBankApiError(
                f"environment must be 'dev' or 'sandbox', got '{environment}'. "
                "Production is not supported. Use sandbox only when the user asks "
                "for it explicitly."
            )
        url = (
            self._config.starkbank_dev_base_url
            if env == "dev"
            else self._config.starkbank_sandbox_base_url
        )
        if _is_forbidden_production_host(url):
            raise StarkBankApiError(
                f"Refusing production base URL for environment '{env}': {url}. "
                "This MCP only calls development or sandbox."
            )
        return url.rstrip("/")

    def _sign_headers(self, body_string: str) -> dict[str, str]:
        from ellipticcurve.ecdsa import Ecdsa

        project_id = self._config.starkbank_project_id
        assert project_id is not None
        access_id = f"project/{project_id}"
        access_time = str(int(time.time()))
        message = f"{access_id}:{access_time}:{body_string}"
        signature = Ecdsa.sign(message, self._load_private_key())
        return {
            "Access-Id": access_id,
            "Access-Time": access_time,
            "Access-Signature": signature.toBase64(),
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "mcp-stark-brain/0.2",
        }

    def request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: Any | None = None,
        environment: str = "dev",
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Signed HTTP request. Returns status + parsed JSON (or text)."""
        self.ensure_configured()
        method_u = method.strip().upper()
        if method_u not in {"GET", "POST", "PATCH", "PUT", "DELETE"}:
            raise StarkBankApiError(f"Unsupported HTTP method: {method}")

        if not path.startswith("/"):
            path = f"/{path}"
        if not path.startswith("/v2/"):
            raise StarkBankApiError(
                f"path must start with /v2/ (got '{path}'). "
                "See https://docs.starkbank.com/api"
            )

        base = self.base_url(environment)
        url = f"{base}{path}"

        body_string = ""
        if body is not None:
            if isinstance(body, str):
                body_string = body
            else:
                body_string = json.dumps(body, separators=(",", ":"), ensure_ascii=False)

        # Drop None query values so callers can pass optional filters freely.
        clean_query: dict[str, Any] | None = None
        if query:
            clean_query = {k: v for k, v in query.items() if v is not None}
            if not clean_query:
                clean_query = None

        # GET signs an empty body; mutating methods sign the exact wire JSON.
        headers = self._sign_headers("" if method_u == "GET" else body_string)
        try:
            with httpx.Client(timeout=timeout) as client:
                if method_u == "GET":
                    response = client.request(
                        method_u, url, params=clean_query, headers=headers
                    )
                else:
                    response = client.request(
                        method_u,
                        url,
                        params=clean_query,
                        headers=headers,
                        content=body_string.encode("utf-8") if body_string else None,
                    )
        except httpx.HTTPError as exc:
            raise StarkBankApiError(f"HTTP request failed: {exc}") from exc

        result: dict[str, Any] = {
            "environment": (
                environment if environment in ALLOWED_ENVIRONMENTS else "dev"
            ),
            "method": method_u,
            "url": str(response.url),
            "status": response.status_code,
            "ok": response.status_code < 400,
        }
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                result["body"] = response.json()
            except ValueError:
                result["body"] = response.text
        else:
            result["body"] = response.text
        return result
