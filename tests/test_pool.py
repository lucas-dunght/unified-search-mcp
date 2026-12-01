"""Tests for KeyPoolManager round-robin, tiered cooldowns, 204 fast-jump, cache, and hybrid mode."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from unified_search.core import execute_web_search
from unified_search.pool import (
    COOLDOWN_QUOTA_SECONDS,
    COOLDOWN_RATELIMIT_SECONDS,
    COOLDOWN_TRANSIENT_SECONDS,
    KeyPoolManager,
    TTLCache,
    key_id,
)
from unified_search.providers import _deduplicate_markdown_blocks


def test_round_robin_rotates_cursor_across_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("TAVILY_KEY_POOL", "tvly-FAKE-TEST-k1,tvly-FAKE-TEST-k2,tvly-FAKE-TEST-k3")
    mgr = KeyPoolManager(state_file=tmp_path / "state.json")

    first = [idx for idx, _ in mgr.get_ordered_keys("tavily")]
    second = [idx for idx, _ in mgr.get_ordered_keys("tavily")]
    third = [idx for idx, _ in mgr.get_ordered_keys("tavily")]
    fourth = [idx for idx, _ in mgr.get_ordered_keys("tavily")]

    assert first == [1, 2, 3]
    assert second == [2, 3, 1]
    assert third == [3, 1, 2]
    assert fourth == [1, 2, 3]


def test_tiered_cooldown_durations(tmp_path: Path):
    mgr = KeyPoolManager(state_file=tmp_path / "state.json")
    k_quota = "tvly-FAKE-TEST-quota"
    k_rate = "tvly-FAKE-TEST-rate"
    k_srv = "tvly-FAKE-TEST-server"

    mgr.mark_failure("tavily", k_quota, 432, "quota exceeded")
    mgr.mark_failure("tavily", k_rate, 429, "rate limit")
    mgr.mark_failure("tavily", k_srv, 503, "unavailable")

    cd_quota = mgr.cooldowns[key_id(k_quota)]
    cd_rate = mgr.cooldowns[key_id(k_rate)]
    cd_srv = mgr.cooldowns[key_id(k_srv)]

    assert "Quota/Auth" in cd_quota["reason"]
    assert "Rate Limit" in cd_rate["reason"]
    assert "Transient" in cd_srv["reason"]
    assert cd_quota["expire_at"] > cd_rate["expire_at"] > cd_srv["expire_at"]
    assert COOLDOWN_QUOTA_SECONDS > COOLDOWN_RATELIMIT_SECONDS > COOLDOWN_TRANSIENT_SECONDS


async def test_http_204_fast_jump_does_not_penalize_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setenv("TAVILY_KEY_POOL", "tvly-FAKE-TEST-a1,tvly-FAKE-TEST-a2")
    monkeypatch.setenv("EXA_KEY_POOL", "exa-FAKE-TEST-b1")
    mgr = KeyPoolManager(state_file=tmp_path / "state.json")
    cache = TTLCache()

    tavily_mock = AsyncMock(return_value=(False, "EMPTY_RESULTS", 204))
    exa_mock = AsyncMock(return_value=(True, "- [Exa Hit](https://example.com/1)\n  Found it.", 200))

    monkeypatch.setattr("unified_search.providers.search_tavily", tavily_mock)
    monkeypatch.setattr("unified_search.providers.search_exa", exa_mock)

    out = await execute_web_search("what is the capital of France", manager=mgr, cache=cache)

    assert "EXA" in out
    assert tavily_mock.await_count == 1  # jumped immediately on 204 without burning key #2
    assert not mgr.is_cooled_down("tvly-FAKE-TEST-a1")


async def test_ttl_cache_avoids_duplicate_provider_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setenv("TAVILY_KEY_POOL", "tvly-FAKE-TEST-c1")
    mgr = KeyPoolManager(state_file=tmp_path / "state.json")
    cache = TTLCache()

    tavily_mock = AsyncMock(return_value=(True, "- [Result](https://example.com)\n  Snippet", 200))
    monkeypatch.setattr("unified_search.providers.search_tavily", tavily_mock)

    out1 = await execute_web_search("cacheable query", manager=mgr, cache=cache)
    out2 = await execute_web_search("cacheable query", manager=mgr, cache=cache)

    assert out1 == out2
    assert tavily_mock.await_count == 1


async def test_hybrid_mode_merges_and_deduplicates_urls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setenv("TAVILY_KEY_POOL", "tvly-FAKE-TEST-h1")
    monkeypatch.setenv("EXA_KEY_POOL", "exa-FAKE-TEST-h1")
    mgr = KeyPoolManager(state_file=tmp_path / "state.json")
    cache = TTLCache()

    tavily_mock = AsyncMock(
        return_value=(
            True,
            "- [Doc A](https://www.example.com/guide/)\n  From Tavily\n\n- [Doc B](https://example.org/b)\n  Unique Tavily",
            200,
        )
    )
    exa_mock = AsyncMock(
        return_value=(
            True,
            "- [Doc A Dup](https://example.com/guide)\n  From Exa\n\n- [Doc C](https://example.net/c)\n  Unique Exa",
            200,
        )
    )
    monkeypatch.setattr("unified_search.providers.search_tavily", tavily_mock)
    monkeypatch.setattr("unified_search.providers.search_exa", exa_mock)

    out = await execute_web_search("compare frameworks", mode="hybrid", manager=mgr, cache=cache)

    assert "HYBRID" in out
    assert "Doc A" in out
    assert "Doc A Dup" not in out
    assert "Doc B" in out
    assert "Doc C" in out


def test_deduplicate_markdown_blocks_normalizes_www_and_trailing_slash():
    merged = _deduplicate_markdown_blocks(
        [
            "- [First](https://www.example.com/path/)\n  One",
            "- [Second](https://example.com/path)\n  Two",
        ]
    )
    assert "First" in merged
    assert "Second" not in merged
