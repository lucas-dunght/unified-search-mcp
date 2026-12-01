"""Tests for OmniSearch 10-intent classifier, sanitizer, parser, conflict detector, and CLI."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from unified_search.omni import (
    EvidenceItem,
    SearchIntent,
    classify_search_intent,
    detect_conflicts,
    execute_omni_search,
    omni_search_self_test,
    sanitize_url,
    trim_ptc_context,
)


def test_omni_search_self_test_passes():
    res = omni_search_self_test()
    assert res["status"] == "PASS"
    assert res["dry_run_verified"] is True
    assert res["url_sanitizer_verified"] is True


def test_sanitize_url_strips_trackers_and_keeps_params():
    dirty = "https://example.com/page?utm_source=x&fbclid=123&gclid=456&page=2#sec"
    clean = sanitize_url(dirty)
    assert "utm_source" not in clean
    assert "fbclid" not in clean
    assert "gclid" not in clean
    assert "page=2" in clean
    assert clean.endswith("#sec")


def test_trim_ptc_context_respects_sentence_boundaries():
    text = ("Sentence one is short. " * 60).strip()
    trimmed = trim_ptc_context(text, max_chars=200)
    assert len(trimmed) <= 200
    assert trimmed.endswith(".")


def test_detect_conflicts_flags_multiple_monetary_figures():
    items = [
        EvidenceItem(url="https://a.example", title="A", snippet="Revenue 10 tỷ VND", provider="TAVILY"),
        EvidenceItem(url="https://b.example", title="B", snippet="Revenue 15 tỷ VND", provider="EXA"),
        EvidenceItem(url="https://c.example", title="C", snippet="Revenue 22 tỷ VND", provider="LINKUP"),
        EvidenceItem(url="https://d.example", title="D", snippet="Revenue 30 tỷ VND", provider="TAVILY"),
    ]
    conflicts = detect_conflicts(items)
    assert len(conflicts) == 1


async def test_execute_omni_search_parses_providers_markdown(monkeypatch: pytest.MonkeyPatch):
    sample_md = (
        "### [Nguồn: EXA | Định tuyến: Lập trình & Kỹ thuật | Key #1]\n\n"
        "- [HTTPX Docs](https://www.python-httpx.org/?utm_source=test)\n"
        "  Async timeout configuration guide.\n\n"
        "- [HTTPX Docs Mirror](https://www.python-httpx.org/?fbclid=999)\n"
        "  Same URL after tracker stripping.\n\n"
        "- [FastMCP Repo](https://github.com/jlowin/fastmcp)\n"
        "  Build MCP servers in Python."
    )
    mock_search = AsyncMock(return_value=sample_md)
    monkeypatch.setattr("unified_search.omni.execute_web_search", mock_search)

    res = await execute_omni_search("python httpx async timeout", profile="quick")

    assert res["status"] == "PASS"
    assert res["intent"] == SearchIntent.CODE_TECH
    assert res["mode"] == "code"
    assert res["results_count"] == 3
    assert res["evidence"][0]["provider"] == "EXA"
    assert res["evidence"][0]["corroborated"] is True
    assert "utm_source" not in res["evidence"][0]["url"]
    assert res["evidence"][2]["corroborated"] is False


async def test_execute_omni_search_url_triggers_web_extract(monkeypatch: pytest.MonkeyPatch):
    mock_extract = AsyncMock(
        return_value="### [Nguồn: Tavily Extract (Key #1) | https://example.com/guide]\n\nFull article content here."
    )
    monkeypatch.setattr("unified_search.omni.execute_web_extract", mock_extract)

    intent, _ = classify_search_intent("https://example.com/guide")
    assert intent == SearchIntent.URL_EXTRACT

    res = await execute_omni_search("https://example.com/guide")
    assert res["status"] == "PASS"
    assert res["intent"] == SearchIntent.URL_EXTRACT
    assert res["results_count"] == 1
    assert res["evidence"][0]["provider"] == "web_extract"
    assert "Full article content here." in res["evidence"][0]["snippet"]
    mock_extract.assert_awaited_once_with(url="https://example.com/guide")
