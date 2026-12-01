"""Tests for FastMCP server registration and pool_status masking."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_search.core import get_pool_status
from unified_search.mcp_server import mcp
from unified_search.pool import KeyPoolManager


async def test_mcp_server_registers_expected_tools():
    assert mcp.name == "Unified Search Pool"
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert {"web_search", "web_extract", "pool_status"}.issubset(tool_names)


def test_get_pool_status_empty_and_masked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    mgr = KeyPoolManager(state_file=tmp_path / "state.json")
    empty_status = get_pool_status(manager=mgr)
    assert "0 key được cấu hình" in empty_status

    fake_tavily = "tvly-FAKE-TEST-998877665544"
    monkeypatch.setenv("TAVILY_KEY_POOL", fake_tavily)
    populated_status = get_pool_status(manager=mgr)
    assert fake_tavily not in populated_status
    assert "tvly...5544" in populated_status
    assert "Key #1" in populated_status
