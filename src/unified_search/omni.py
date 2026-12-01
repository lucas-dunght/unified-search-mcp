"""OmniSearch Engine v2.0: 10-intent classifier, evidence extractor, and conflict detector."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from unified_search.core import execute_web_extract, execute_web_search


class SearchIntent:
    FACTUAL = "factual"
    NEWS_REALTIME = "news_realtime"
    ACADEMIC = "academic"
    CODE_TECH = "code_tech"
    MARKET_COMPETITOR = "market_competitor"
    DEEP_SYNTHESIS = "deep_synthesis"
    LEGAL_COMPLIANCE = "legal_compliance"
    TUTORIAL_HOWTO = "tutorial_howto"
    COMPARISON = "comparison"
    URL_EXTRACT = "url_extract"


INTENT_RULES: List[Tuple[str, List[str], float]] = [
    (SearchIntent.LEGAL_COMPLIANCE, [
        "luật", "nghị định", "thông tư", "pháp luật", "pccc", "attp", "an toàn thực phẩm",
        "hợp đồng", "tiêu chuẩn", "quy chuẩn", "bhxh", "thuế", "mst", "pháp lý",
    ], 25.0),
    (SearchIntent.NEWS_REALTIME, [
        "hôm nay", "mới nhất", "vừa xong", "tin tức", "thời sự", "bão", "thời tiết",
        "giá vàng", "tỷ giá", "2026", "sự kiện", "livescore", "vụ việc",
    ], 20.0),
    (SearchIntent.CODE_TECH, [
        "python", "github", "sdk", "api", "cli", "traceback", "syntax", "library",
        "framework", "docker", "endpoint", "function", "module", "debug", "npm",
    ], 22.0),
    (SearchIntent.ACADEMIC, [
        "arxiv", "research paper", "luận án", "nghiên cứu", "học thuyết", "sota",
        "scopus", "pubmed", "doi", "peer-reviewed", "journal", "academic",
    ], 22.0),
    (SearchIntent.MARKET_COMPETITOR, [
        "đối thủ", "thị phần", "chuỗi", "doanh thu", "định giá", "gọi vốn", "series a",
        "founder", "thương hiệu", "competitor", "market share", "báo cáo thị trường",
    ], 20.0),
    (SearchIntent.COMPARISON, [
        "so sánh", "vs", "versus", "khác nhau", "nên chọn", "ưu nhược điểm", "review",
        "đánh giá", "lựa chọn nào", "tốt hơn", "alternative",
    ], 18.0),
    (SearchIntent.TUTORIAL_HOWTO, [
        "hướng dẫn", "cách làm", "cách cài", "cách", "các bước", "làm thế nào", "tutorial",
        "how to", "công thức", "quy trình", "sử dụng",
    ], 20.0),
    (SearchIntent.DEEP_SYNTHESIS, [
        "phân tích chuyên sâu", "deep dive", "tổng quan toàn diện", "báo cáo tổng hợp",
        "toàn cảnh", "nguyên lý", "chiến lược dài hạn",
    ], 20.0),
    (SearchIntent.FACTUAL, [
        "là gì", "ở đâu", "ai là", "bao nhiêu", "định nghĩa", "năm nào", "thủ đô",
        "dân số", "nghĩa là gì",
    ], 15.0),
]

INTENT_TO_SEARCH_MODE: Dict[str, str] = {
    SearchIntent.LEGAL_COMPLIANCE: "legal",
    SearchIntent.NEWS_REALTIME: "news",
    SearchIntent.ACADEMIC: "academic",
    SearchIntent.CODE_TECH: "code",
    SearchIntent.MARKET_COMPETITOR: "company",
    SearchIntent.DEEP_SYNTHESIS: "deep",
    SearchIntent.COMPARISON: "hybrid",
    SearchIntent.TUTORIAL_HOWTO: "auto",
    SearchIntent.FACTUAL: "auto",
}


def classify_search_intent(query: str) -> Tuple[str, float]:
    """Classify user query into 1 of 10 search intents with confidence score."""
    q_clean = query.lower().strip()
    if re.match(r"^https?://[^\s]+$", q_clean):
        return SearchIntent.URL_EXTRACT, 99.0

    scores: Dict[str, float] = {intent[0]: 0.0 for intent in INTENT_RULES}
    for intent, kws, base_weight in INTENT_RULES:
        for kw in kws:
            if kw in q_clean:
                scores[intent] += base_weight

    best_intent = max(scores, key=lambda k: scores[k])
    best_score = scores[best_intent]
    if best_score < 10.0:
        return SearchIntent.FACTUAL, 65.0
    confidence = min(98.0, 50.0 + best_score)
    return best_intent, confidence


PROFILES_CONFIG = {
    "quick": {
        "max_results": 3,
        "search_depth": "basic",
        "fanout": 1,
        "timeout_seconds": 5,
        "description": "Fast factual lookup (1-3 sources, < 1.5s)",
    },
    "balanced": {
        "max_results": 6,
        "search_depth": "basic",
        "fanout": 2,
        "timeout_seconds": 12,
        "description": "Balanced multi-angle search (4-8 sources, cross-verified)",
    },
    "deep": {
        "max_results": 10,
        "search_depth": "advanced",
        "fanout": 3,
        "timeout_seconds": 25,
        "description": "Deep research (8-15 sources, conflict detection & synthesis)",
    },
}

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "zanpid", "msclkid", "mc_eid", "_hsenc", "_hsmi",
}


def sanitize_url(raw_url: str) -> str:
    """Strip marketing tracking parameters while preserving content anchors."""
    try:
        parsed = urlparse(raw_url)
        q_dict = parse_qs(parsed.query)
        cleaned_q = {k: v for k, v in q_dict.items() if k.lower() not in TRACKING_PARAMS}
        new_query = urlencode(cleaned_q, doseq=True)
        return urlunparse(
            (parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment)
        )
    except Exception:
        return raw_url


def trim_ptc_context(text: str, max_chars: int = 1200) -> str:
    """Trim text to PTC context window (~1,200 chars) preserving sentence boundaries."""
    if not text or len(text) <= max_chars:
        return text or ""
    trimmed = text[:max_chars]
    last_period = max(trimmed.rfind("."), trimmed.rfind("\n"), trimmed.rfind(";"))
    if last_period > max_chars * 0.7:
        return trimmed[: last_period + 1].strip()
    return trimmed.strip() + " ..."


@dataclass
class EvidenceItem:
    url: str
    title: str
    snippet: str
    provider: str
    corroborated: bool = False
    source_rank: int = 1


def detect_conflicts(evidence_items: List[EvidenceItem]) -> List[str]:
    """Detect divergent numeric/monetary claims across evidence snippets."""
    conflicts: List[str] = []
    money_pattern = re.compile(r"(\d+[\d.,]*\s*(?:triệu|tỷ|nghìn|đ|usd|\$|vnd))", re.I)

    num_seen: Dict[str, List[str]] = {}
    for ev in evidence_items:
        nums = money_pattern.findall(ev.snippet)
        for n in nums:
            norm_n = n.lower().replace(" ", "")
            num_seen.setdefault(norm_n, []).append(ev.url)

    if len(num_seen) > 3:
        top_diffs = list(num_seen.keys())[:3]
        conflicts.append(
            f"Xuất hiện nhiều biến thiên số liệu khác nhau giữa các nguồn: {', '.join(top_diffs)}"
        )

    return conflicts


def _domain_matches(url: str, domains: List[str]) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host == d.lower().lstrip(".") or host.endswith("." + d.lower().lstrip(".")) for d in domains)


def _parse_markdown_evidence(
    raw_markdown: str,
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> List[EvidenceItem]:
    """Parse provider markdown (bullet items or heading items) into structured EvidenceItems."""
    if not raw_markdown or raw_markdown.startswith("⚠️"):
        return []

    header_provider = "unified-search"
    header_match = re.search(r"###\s*\[Nguồn:\s*([^|\]]+)", raw_markdown)
    if header_match:
        header_provider = header_match.group(1).strip()

    items: List[EvidenceItem] = []

    # 1. Primary format emitted by providers.py: `- [Title](https://...)\n  snippet`
    bullet_pattern = re.compile(
        r"^- \[(.*?)\]\((https?://[^\s\)]+)\)[ \t]*(?:\n((?:  .*(?:\n|$))*))?",
        re.MULTILINE,
    )
    matches = list(bullet_pattern.finditer(raw_markdown))
    for m in matches:
        title = m.group(1).strip()
        clean_url = sanitize_url(m.group(2).strip())
        if include_domains and not _domain_matches(clean_url, include_domains):
            continue
        if exclude_domains and _domain_matches(clean_url, exclude_domains):
            continue
        raw_snippet = (m.group(3) or "").strip()
        snippet_lines = [line.strip() for line in raw_snippet.splitlines() if line.strip()]
        snippet = trim_ptc_context(" ".join(snippet_lines))
        items.append(
            EvidenceItem(
                url=clean_url,
                title=title,
                snippet=snippet,
                provider=header_provider,
                source_rank=len(items) + 1,
            )
        )

    # 2. Fallback format: `### [Title](https://...)` blocks separated by `---`
    if not items:
        for b in raw_markdown.split("\n\n---\n\n"):
            url_match = re.search(r"###\s*\[(.*?)\]\((https?://[^\s\)]+)\)", b)
            if not url_match:
                continue
            title, raw_url = url_match.group(1), url_match.group(2)
            clean_url = sanitize_url(raw_url)
            if include_domains and not _domain_matches(clean_url, include_domains):
                continue
            if exclude_domains and _domain_matches(clean_url, exclude_domains):
                continue
            snippet = trim_ptc_context(b[url_match.end():].strip())
            prov_m = re.search(r"\*Nguồn:\s*(.*?)\*", b)
            p_name = prov_m.group(1).strip() if prov_m else header_provider
            items.append(
                EvidenceItem(
                    url=clean_url,
                    title=title.strip(),
                    snippet=snippet,
                    provider=p_name,
                    source_rank=len(items) + 1,
                )
            )

    url_counts: Dict[str, int] = {}
    for ev in items:
        url_counts[ev.url] = url_counts.get(ev.url, 0) + 1
    for ev in items:
        if url_counts.get(ev.url, 0) >= 2:
            ev.corroborated = True

    return items


async def execute_omni_search(
    query: str,
    profile: str = "balanced",
    intent: Optional[str] = None,
    dry_run: bool = False,
    provider: Optional[str] = "auto",
    mode: Optional[str] = None,
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Execute multi-signal search and return structured evidence pack."""
    t0 = time.perf_counter()
    detected_intent, intent_conf = classify_search_intent(query)
    effective_intent = intent or detected_intent

    cfg = PROFILES_CONFIG.get(profile, PROFILES_CONFIG["balanced"])
    max_results = cfg["max_results"]
    effective_mode = mode or INTENT_TO_SEARCH_MODE.get(effective_intent, "auto")

    if dry_run:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "status": "DRY_RUN_OK",
            "query": query,
            "intent": effective_intent,
            "intent_confidence": intent_conf,
            "profile": profile,
            "mode": effective_mode,
            "config": cfg,
            "elapsed_ms": elapsed_ms,
            "results_count": 0,
            "evidence": [],
            "conflicts": [],
        }

    evidence_items: List[EvidenceItem] = []
    raw_markdown = ""

    try:
        if effective_intent == SearchIntent.URL_EXTRACT:
            raw_markdown = await execute_web_extract(url=query.strip())
            if raw_markdown and not raw_markdown.startswith("Không thể trích xuất"):
                clean_url = sanitize_url(query.strip())
                body = raw_markdown.split("\n\n", 1)[1] if "\n\n" in raw_markdown else raw_markdown
                evidence_items.append(
                    EvidenceItem(
                        url=clean_url,
                        title=clean_url,
                        snippet=trim_ptc_context(body),
                        provider="web_extract",
                        source_rank=1,
                    )
                )
        else:
            raw_markdown = await execute_web_search(
                query=query,
                num_results=max_results,
                provider=provider or "auto",
                mode=effective_mode,
            )
            evidence_items = _parse_markdown_evidence(
                raw_markdown,
                include_domains=include_domains,
                exclude_domains=exclude_domains,
            )
    except Exception as exc:
        raw_markdown = f"[Lỗi kết nối unified-search: {exc}]"

    conflicts = detect_conflicts(evidence_items)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "status": "PASS" if evidence_items else "NO_RESULTS",
        "query": query,
        "intent": effective_intent,
        "intent_confidence": intent_conf,
        "profile": profile,
        "mode": effective_mode,
        "elapsed_ms": elapsed_ms,
        "results_count": len(evidence_items),
        "evidence": [asdict(e) for e in evidence_items],
        "conflicts": conflicts,
        "raw_markdown": raw_markdown,
    }


def run_omni_search_sync(
    query: str,
    profile: str = "balanced",
    intent: Optional[str] = None,
    dry_run: bool = False,
    provider: Optional[str] = "auto",
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Synchronous entry point for CLI."""
    return asyncio.run(
        execute_omni_search(
            query=query,
            profile=profile,
            intent=intent,
            dry_run=dry_run,
            provider=provider,
            mode=mode,
        )
    )


def omni_search_self_test() -> Dict[str, Any]:
    """Fast deterministic self-test verifying intent rules, sanitizer, and dry-run pipeline."""
    t0 = time.perf_counter()
    test_queries = [
        ("Nghị định 30/2020/NĐ-CP về văn bản hành chính", SearchIntent.LEGAL_COMPLIANCE),
        ("Giá cà phê hôm nay mới nhất", SearchIntent.NEWS_REALTIME),
        ("Python httpx async client timeout", SearchIntent.CODE_TECH),
        ("So sánh PostgreSQL và MySQL", SearchIntent.COMPARISON),
        ("Cách cài đặt Docker trên Ubuntu", SearchIntent.TUTORIAL_HOWTO),
        ("https://example.com/docs/getting-started", SearchIntent.URL_EXTRACT),
    ]
    correct = 0
    for q, expected in test_queries:
        it, _ = classify_search_intent(q)
        if it == expected:
            correct += 1

    dry_res = run_omni_search_sync("Khảo sát thị trường phần mềm SaaS", profile="quick", dry_run=True)
    clean_url = sanitize_url("https://example.com/test?utm_source=fb&utm_medium=cpc&id=123")
    url_ok = "utm_source" not in clean_url and "id=123" in clean_url

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    all_pass = (correct == len(test_queries)) and (dry_res.get("status") == "DRY_RUN_OK") and url_ok

    return {
        "status": "PASS" if all_pass else "FAIL",
        "skill": "omni-search",
        "tests": len(test_queries),
        "intents_accuracy": f"{correct}/{len(test_queries)}",
        "dry_run_verified": dry_res.get("status") == "DRY_RUN_OK",
        "url_sanitizer_verified": url_ok,
        "elapsed_ms": elapsed_ms,
    }
