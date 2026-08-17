"""Pytest entrypoint: make `mcp_stark_brain` importable from `src/` without installing it.

See devtools/bootstrap.py for why this is needed (hatchling cannot editable-install
a package that is renamed at build time from a flat `src/` layout).
"""

from devtools.bootstrap import ensure_importable

ensure_importable()
