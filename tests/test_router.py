"""Tests for weighted multi-signal QueryRouter and anti-hijacking rules."""

from __future__ import annotations

from unified_search.router import QueryRouter


def test_legal_anti_hijacking_over_company():
    order, label, params = QueryRouter.route("quy định đóng BHXH cho công ty mới nhất năm 2026")
    assert order[0] == "tavily"
    assert "Legal" in label
    assert params["tavily"]["topic"] == "general"


def test_news_and_company_routes_to_news():
    order, label, _ = QueryRouter.route("tin tức mới nhất về startup hôm nay")
    assert order[0] == "tavily"
    assert "Realtime" in label or "Thời sự" in label


def test_academic_routes_to_exa_research_paper():
    order, label, params = QueryRouter.route("arxiv research paper on multi-agent RAG sota")
    assert order[0] == "exa"
    assert "Paper" in label
    assert params["exa"]["category"] == "research paper"


def test_code_and_explicit_github_routes_to_exa():
    order_code, _, params_code = QueryRouter.route("python httpx async client timeout traceback")
    assert order_code[0] == "exa"
    assert params_code["exa"]["category"] is None

    order_gh, _, params_gh = QueryRouter.route("open source mcp server on github python")
    assert order_gh[0] == "exa"
    assert params_gh["exa"]["category"] == "github"


def test_company_english_vs_vietnamese_category():
    order_en, _, params_en = QueryRouter.route("startup series a funding round competitors")
    assert order_en[0] == "exa"
    assert params_en["exa"]["category"] == "company"

    order_vn, _, params_vn = QueryRouter.route("nhà sáng lập và gọi vốn startup tại Việt Nam")
    assert order_vn[0] == "exa"
    assert params_vn["exa"]["category"] is None


def test_deep_synthesis_routes_to_linkup():
    order, label, params = QueryRouter.route("deep dive comprehensive analysis of vector databases")
    assert order[0] == "linkup"
    assert "Deep Synthesis" in label
    assert params["linkup"]["output_type"] == "sourcedAnswer"


def test_default_fallback_routes_to_tavily():
    order, label, _ = QueryRouter.route("what is the capital of France")
    assert order == ["tavily", "exa", "linkup"]
    assert "Fact RAG" in label


def test_manual_provider_and_mode_overrides():
    order_p, label_p, _ = QueryRouter.route("hello world", manual_provider="linkup")
    assert order_p[0] == "linkup"
    assert "LINKUP" in label_p

    order_m, _, params_m = QueryRouter.route("hello world", manual_mode="academic")
    assert order_m[0] == "exa"
    assert params_m["exa"]["category"] == "research paper"
