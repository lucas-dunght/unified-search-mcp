"""Shared pytest fixtures ensuring complete isolation from host env and state files."""

from __future__ import annotations

import pytest

from unified_search.env import reset_env_cache


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Prevent tests from reading host ~/.mcp_env or touching host /tmp state."""
    reset_env_cache()
    monkeypatch.setenv("UNIFIED_SEARCH_DISABLE_HOME_ENV", "1")
    monkeypatch.setenv("UNIFIED_SEARCH_STATE_FILE", str(tmp_path / "pool_state.json"))
    for var in (
        "TAVILY_KEY_POOL",
        "TAVILY_API_KEY",
        "EXA_KEY_POOL",
        "EXA_API_KEY",
        "LINKUP_KEY_POOL",
        "LINKUP_API_KEY",
        "UNIFIED_SEARCH_ENV_FILE",
    ):
        monkeypatch.delenv(var, raising=False)
    yield
    reset_env_cache()
