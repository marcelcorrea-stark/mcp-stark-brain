"""GCP helpers: Datastore and Cloud Logging via Application Default Credentials.

Design choices:
- Authentication uses ADC (`gcloud auth application-default login`), i.e. the
  developer's own identity. No service account keys are distributed.
- There is no fixed project: every query takes an explicit `project` so the
  developer/LLM can switch between microservice projects freely within a session
  without mutating the global `gcloud config`.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

_ADC_HELP = (
    "GCP credentials not found. Run:\n"
    "  gcloud auth login\n"
    "  gcloud auth application-default login\n"
    "The MCP uses your own identity (ADC); no service account key is needed."
)

# Rough GCP project id shape: 6-30 chars, lowercase letters/digits/hyphens.
_PROJECT_ID_RE = re.compile(r"\b([a-z][a-z0-9-]{4,28}[a-z0-9])\b")
_PROJECT_HINT_RE = re.compile(r"project[\s_-]*(id)?", re.IGNORECASE)


class GcpError(RuntimeError):
    """User-facing GCP error (safe to show; no secrets)."""


@dataclass
class ProjectCandidate:
    project: str
    path: str
    snippet: str


def _ensure_adc() -> None:
    try:
        import google.auth
        from google.auth.exceptions import DefaultCredentialsError

        try:
            google.auth.default()
        except DefaultCredentialsError as exc:
            raise GcpError(_ADC_HELP) from exc
    except ImportError as exc:  # pragma: no cover - dependency guaranteed by pyproject
        raise GcpError("google-auth is not installed.") from exc


# --- Datastore ----------------------------------------------------------


def query_datastore(
    project: str,
    kind: str,
    filters: list[tuple[str, str, Any]] | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Run a Datastore query.

    `filters` is a list of (property, operator, value), e.g. ("status", "=", "failed").
    """
    if not project:
        raise GcpError("A GCP `project` is required (pass it explicitly per call).")
    _ensure_adc()
    try:
        from google.cloud import datastore

        client = datastore.Client(project=project)
        query = client.query(kind=kind)
        for prop, op, value in filters or []:
            try:
                from google.cloud.datastore.query import PropertyFilter

                query.add_filter(filter=PropertyFilter(prop, op, value))
            except ImportError:
                query.add_filter(prop, op, value)
        entities = list(query.fetch(limit=max(1, min(limit, 500))))
    except GcpError:
        raise
    except Exception as exc:
        raise GcpError(f"Datastore query failed on project '{project}': {exc}") from exc

    results: list[dict[str, Any]] = []
    for entity in entities:
        record = dict(entity)
        if entity.key is not None:
            record["__key__"] = entity.key.flat_path
        results.append(_jsonable(record))
    return results


# --- Cloud Logging ------------------------------------------------------


def query_logs(
    project: str,
    filter_: str,
    order: str = "desc",
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Query Cloud Logging (Log Explorer) with an advanced filter string.

    `filter_` uses the Logging query language, e.g.
    'resource.type="cloud_run_revision" AND severity>=ERROR'.
    """
    if not project:
        raise GcpError("A GCP `project` is required (pass it explicitly per call).")
    _ensure_adc()
    try:
        from google.cloud import logging_v2

        client = logging_v2.Client(project=project)
        order_by = logging_v2.DESCENDING if order.lower() == "desc" else logging_v2.ASCENDING
        iterator = client.list_entries(filter_=filter_, order_by=order_by)
        entries = list(itertools.islice(iterator, max(1, min(limit, 500))))
    except GcpError:
        raise
    except Exception as exc:
        raise GcpError(f"Cloud Logging query failed on project '{project}': {exc}") from exc

    results: list[dict[str, Any]] = []
    for entry in entries:
        results.append(
            {
                "timestamp": entry.timestamp.isoformat() if entry.timestamp else None,
                "severity": entry.severity,
                "log_name": entry.log_name,
                "resource": getattr(entry.resource, "type", None),
                "payload": _jsonable(entry.payload),
            }
        )
    return results


# --- project resolution -------------------------------------------------


def resolve_project_candidates(
    indexer, microservice: str, limit: int = 5
) -> list[ProjectCandidate]:
    """Best-effort mapping microservice -> GCP project, mined from the docs.

    Scans the top doc chunks for the microservice and extracts project-id-like
    tokens that appear near the word "project".
    """
    query = f"{microservice} gcp project id datastore"
    hits = indexer.search(query=query, limit=limit)
    candidates: list[ProjectCandidate] = []
    seen: set[str] = set()
    for hit in hits:
        for line in hit.text.splitlines():
            if not _PROJECT_HINT_RE.search(line):
                continue
            for match in _PROJECT_ID_RE.findall(line):
                if match in seen or match in {"project", "projects"}:
                    continue
                seen.add(match)
                candidates.append(
                    ProjectCandidate(
                        project=match,
                        path=hit.path,
                        snippet=line.strip()[:200],
                    )
                )
    return candidates


# --- helpers ------------------------------------------------------------


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
