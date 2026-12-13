"""LeadPilot backend package."""

from __future__ import annotations

import importlib
import sys


def ensure_safe_json_backends() -> None:
    """Fall back to stdlib json if optional C-extension JSON modules fail to load."""
    for mod_name in ("ujson", "orjson"):
        if mod_name in sys.modules:
            continue
        try:
            importlib.import_module(mod_name)
        except (ImportError, OSError):
            # FastAPI only catches ModuleNotFoundError for these optional modules;
            # mapping them to None lets FastAPI fall back to standard json.
            sys.modules[mod_name] = None  # type: ignore[assignment]


ensure_safe_json_backends()
