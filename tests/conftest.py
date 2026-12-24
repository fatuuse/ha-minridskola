"""Load the integration's pure modules without Home Assistant.

parsers, summaries, errors, const and api do not import Home Assistant. aiohttp is
replaced by a stub when it is not installed; tests never touch the network.
"""

from __future__ import annotations

import asyncio
import inspect
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
FIXTURES = ROOT / "fixtures"

# pytest-homeassistant-custom-component patches habluetooth.util.recover_adapter in
# an autouse fixture, but newer habluetooth no longer has it. Provide a no-op so
# the patch has something to replace. Remove when the plugin is fixed upstream.
try:
    import habluetooth.util as _habluetooth_util
except ImportError:
    pass
else:
    if not hasattr(_habluetooth_util, "recover_adapter"):

        async def _recover_adapter(*_args: object, **_kwargs: object) -> bool:
            return False

        _habluetooth_util.recover_adapter = _recover_adapter  # type: ignore[attr-defined]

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

# Home Assistant tests need its test plugin; skip them without it.
try:
    import pytest_homeassistant_custom_component  # noqa: F401
except ImportError:
    collect_ignore = ["test_config_flow.py", "test_init.py"]

_pkg = types.ModuleType("minridskola")
_pkg.__path__ = [str(ROOT.parent / "custom_components" / "minridskola")]
sys.modules["minridskola"] = _pkg


# Async tests run under pytest-asyncio (installed with the Home Assistant test
# plugin). Without it, run them with asyncio.run so the tests work locally too.
try:
    import pytest_asyncio  # noqa: F401
except ImportError:

    @pytest.hookimpl(tryfirst=True)
    def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
        if not inspect.iscoroutinefunction(pyfuncitem.obj):
            return None
        args = {
            name: pyfuncitem.funcargs[name] for name in pyfuncitem._fixtureinfo.argnames
        }
        asyncio.run(pyfuncitem.obj(**args))
        return True
