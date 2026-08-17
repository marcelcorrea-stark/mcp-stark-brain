"""Dev-only bootstrap to import `mcp_stark_brain` directly from `src/`.

Not needed by end users: the built wheel (see README, section 5) ships `src/*`
as the `mcp_stark_brain` package via a `pyproject.toml` build-time rename, so
`import mcp_stark_brain` just works once installed. Locally, without building,
there is no directory literally named `mcp_stark_brain`, so this registers it
as an alias pointing at `src/` for tests and dev scripts.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"


def ensure_importable() -> None:
    """Make `import mcp_stark_brain` work when running from a source checkout."""
    if "mcp_stark_brain" in sys.modules:
        return
    spec = importlib.util.spec_from_file_location(
        "mcp_stark_brain",
        _SRC / "__init__.py",
        submodule_search_locations=[str(_SRC)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not locate mcp_stark_brain sources under {_SRC}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["mcp_stark_brain"] = module
    spec.loader.exec_module(module)
