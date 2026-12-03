"""Load the integration's pure modules without Home Assistant.

parsers, summaries, errors, const and api do not import Home Assistant. aiohttp is
replaced by a stub when it is not installed; tests never touch the network.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).parent
FIXTURES = ROOT / "fixtures"

try:
    import aiohttp  # noqa: F401
except ImportError:
    stub = types.ModuleType("aiohttp")

    class ClientError(Exception):
        """Stub of aiohttp.ClientError."""

    class ClientTimeout:
        """Stub of aiohttp.ClientTimeout."""

        def __init__(self, total: float | None = None) -> None:
            self.total = total

    stub.ClientError = ClientError  # type: ignore[attr-defined]
    stub.ClientTimeout = ClientTimeout  # type: ignore[attr-defined]
    stub.ClientSession = object  # type: ignore[attr-defined]
    sys.modules["aiohttp"] = stub

# Config flow tests need Home Assistant's test plugin; skip them without it.
try:
    import pytest_homeassistant_custom_component  # noqa: F401
except ImportError:
    collect_ignore = ["test_config_flow.py"]

_pkg = types.ModuleType("minridskola")
_pkg.__path__ = [str(ROOT.parent / "custom_components" / "minridskola")]
sys.modules["minridskola"] = _pkg
