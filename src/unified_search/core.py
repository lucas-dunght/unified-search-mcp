"""Pure Python async/sync entry points for search, URL extraction, and pool status."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import List, Optional

from unified_search.env import scrub_secrets
from unified_search.pool import KeyPoolManager, TTLCache, key_id, pool_mgr, search_cache
from unified_search.providers import (
    _deduplicate_markdown_blocks,
    _execute_single_provider,
    extract_exa,
    extract_tavily,
)
from unified_search.router import QueryRouter

logger = logging.getLogger("unified-search")


async def execute_web_search(
    query: str,
    num_results: int = 5,
    provider: Optional[str] = "auto",
    mode: Optional[str] = "auto",
    *,
    manager: Optional[KeyPoolManager] = None,
    cache: Optional[TTLCache] = None,
) -> str:
    """Smart multi-signal web search with intra-provider round-robin and failover."""
    mgr = manager or pool_mgr
    ttl_cache = cache if cache is not None else search_cache

    clamped_results = max(1, min(int(num_results or 5), 15))
    manual_p = None if provider in (None, "auto", "") else provider.strip().lower()
    manual_m = None if mode in (None, "auto", "") else mode.strip().lower()

    cache_key = (
        f"{query.strip().lower()}|{clamped_results}|{manual_p or 'auto'}|{manual_m or 'auto'}"
    )
    cached_resp = ttl_cache.get(cache_key)
    if cached_resp:
        logger.info("Cache HIT for query: '%s'", query[:50])
        return cached_resp

    provider_order, intent_label, provider_custom_params = QueryRouter.route(
        query, manual_provider=manual_p, manual_mode=manual_m
    )

    errors_encountered: List[str] = []

    if manual_m == "hybrid":
        top_two = provider_order[:2]
        logger.info("HYBRID mode: running %s + %s in parallel", top_two[0].upper(), top_two[1].upper())
        tasks = [
            _execute_single_provider(
                p,
                query,
                clamped_results,
                provider_custom_params.get(p, {}),
                errors_encountered,
                manager=mgr,
            )
            for p in top_two
        ]
        results = await asyncio.gather(*tasks)
        valid_results = [r for r in results if r is not None]

        if valid_results:
            sources_tag = " + ".join([f"{r[0].upper()} (Key #{r[1]})" for r in valid_results])
            merged_body = _deduplicate_markdown_blocks([r[2] for r in valid_results])
            final_text = (
                f"### [Nguồn: HYBRID ({sources_tag}) | Định tuyến: {intent_label}]\n\n{merged_body}"
            )
            ttl_cache.set(cache_key, final_text)
            return final_text

    logger.info(
        "Routing: %s | Order: %s",
        intent_label,
        " -> ".join([p.upper() for p in provider_order]),
    )

    for provider_name in provider_order:
        custom_cfg = provider_custom_params.get(provider_name, {})
        res = await _execute_single_provider(
            provider_name,
            query,
            clamped_results,
            custom_cfg,
            errors_encountered,
            manager=mgr,
        )
        if res is not None:
            p_used, key_idx, content = res
            logger.info("Search succeeded via %s [Key #%d] (%s)", p_used.upper(), key_idx, intent_label)
            header = f"### [Nguồn: {p_used.upper()} | Định tuyến: {intent_label} | Key #{key_idx}]\n\n"
            final_text = header + content
            ttl_cache.set(cache_key, final_text)
            return final_text

    all_keys = mgr.get_all_configured_keys()
    err_summary = "\n".join([f"- {scrub_secrets(e, all_keys)}" for e in errors_encountered])
    return (
        "⚠️ Không thể lấy kết quả tìm kiếm: Tất cả các API Key của Tavily, Exa và Linkup "
        "đều đã cạn hạn mức (Quota Exceeded), gặp Rate Limit hoặc không tìm thấy dữ liệu.\n\n"
        f"Chi tiết ghi nhận:\n{err_summary}"
    )


async def execute_web_extract(
    url: str,
    *,
    manager: Optional[KeyPoolManager] = None,
) -> str:
    """Extract full page text from a URL via Tavily Extract with Exa Contents fallback."""
    mgr = manager or pool_mgr
    logger.info("Starting web_extract: %s", url)

    # 1. Try Tavily Extract
    for idx, key in mgr.get_ordered_keys("tavily"):
        if mgr.is_cooled_down(key):
            continue
        ok, raw, status = await extract_tavily(url, key)
        if ok:
            mgr.record_success("tavily", key)
            if len(raw) > 25000:
                raw = (
                    raw[:25000]
                    + "\n\n... *(Nội dung dài, đã rút gọn 25,000 ký tự đầu tiên để tiết kiệm token)*"
                )
            return f"### [Nguồn: Tavily Extract (Key #{idx}) | {url}]\n\n{raw}"
        if status != 204:
            mgr.mark_failure("Tavily Extract", key, status, raw)

    # 2. Fallback to Exa Contents
    for idx, key in mgr.get_ordered_keys("exa"):
        if mgr.is_cooled_down(key):
            continue
        ok, raw, status = await extract_exa(url, key)
        if ok:
            mgr.record_success("exa", key)
            if len(raw) > 25000:
                raw = (
                    raw[:25000]
                    + "\n\n... *(Nội dung dài, đã rút gọn 25,000 ký tự đầu tiên để tiết kiệm token)*"
                )
            return f"### [Nguồn: Exa Contents (Key #{idx}) | {url}]\n\n{raw}"
        if status != 204:
            mgr.mark_failure("Exa Contents", key, status, raw)

    return f"Không thể trích xuất nội dung từ URL {url} qua các key hiện có."


def get_pool_status(*, manager: Optional[KeyPoolManager] = None) -> str:
    """Return formatted key pool health, round-robin cursor, cooldowns, and routing summary."""
    mgr = manager or pool_mgr
    mgr._load_state()
    now = time.time()
    tavily_keys = mgr.get_keys("tavily")
    exa_keys = mgr.get_keys("exa")
    linkup_keys = mgr.get_keys("linkup")

    def format_provider(p_code: str, name: str, keys: List[str], desc: str) -> str:
        if not keys:
            return f"**{name}** ({desc}): 0 key được cấu hình"
        active = 0
        cooled = 0
        next_idx = (mgr.rr_cursor.get(p_code, 0) % len(keys)) + 1
        details = []
        for idx, k in enumerate(keys, 1):
            masked = mgr.mask_key(k)
            stat = mgr.stats.get(f"{p_code}:{masked}", {"ok": 0, "err": 0})
            stat_str = f"OK: {stat.get('ok', 0)} | Lỗi: {stat.get('err', 0)}"
            pointer_mark = " 🎯 *(Key kế tiếp)*" if idx == next_idx else ""

            cd_info = mgr.cooldowns.get(key_id(k))
            if cd_info and now < cd_info.get("expire_at", 0):
                rem = int(cd_info["expire_at"] - now)
                reason = cd_info.get("reason", "Cooldown")
                cooled += 1
                details.append(
                    f"  - Key #{idx} (`{masked}`): ⏳ {reason} - còn {rem}s [{stat_str}]{pointer_mark}"
                )
            else:
                active += 1
                details.append(
                    f"  - Key #{idx} (`{masked}`): ✅ Sẵn sàng [{stat_str}]{pointer_mark}"
                )
        lines = [
            f"**{name}** ({desc}): {len(keys)} key ({active} khả dụng, {cooled} cooldown) | Con trỏ kế tiếp: **Key #{next_idx}**"
        ]
        lines.extend(details)
        return "\n".join(lines)

    report = [
        "## Trạng thái Unified Search Key Pool v2.0 (Smart Multi-Signal Engine)",
        f"- Thời gian kiểm tra: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- File trạng thái chia sẻ: `{mgr.state_file}`",
        "",
        "### 1. Tình trạng Kho API Key & Cân bằng tải (Round-Robin):",
        format_provider("tavily", "Tavily", tavily_keys, "Pháp lý VN, thời sự, dữ liệu thực tế, Q&A RAG"),
        "",
        format_provider("exa", "Exa", exa_keys, "Bài báo khoa học/arXiv, GitHub/code, Startup, Neural search"),
        "",
        format_provider("linkup", "Linkup", linkup_keys, "Nghiên cứu chuyên sâu (Deep Synthesis), báo cáo đa nguồn"),
        "",
        "### 2. Ma trận Định tuyến Đa Tín Hiệu Có Trọng Số (v2):",
        "- **Pháp lý / Thuế / Bảo hiểm / Chính sách VN ('luật', 'nghị định', 'bhxh', 'thuế'...)**: `Tavily (General + Answer) -> Linkup -> Exa`",
        "- **Thời sự / Tin nóng / Giá cả hôm nay ('hôm nay', 'mới nhất', 'giá vàng', 'thời tiết'...)**: `Tavily (Realtime) -> Linkup -> Exa`",
        "- **Học thuật / Bài báo khoa học ('arxiv', 'research paper', 'luận án', 'sota'...)**: `Exa (Research Paper) -> Linkup -> Tavily`",
        "- **Lập trình / Kỹ thuật / Mã nguồn ('github', 'python', 'sdk', 'api', 'traceback'...)**: `Exa (Auto/Code) -> Tavily -> Linkup`",
        "- **Hồ sơ Startup / Gọi vốn / Đối thủ ('startup', 'series a', 'founder', 'competitors'...)**: `Exa (Market) -> Linkup -> Tavily`",
        "- **Nghiên cứu chuyên sâu ('tìm hiểu sâu', 'phân tích toàn diện', 'deep dive'...)**: `Linkup (Sourced Answer) -> Exa -> Tavily`",
        "- **Chế độ Hybrid (`mode='hybrid'`)**: Chạy song song 2 công cụ đầu bảng, khử trùng lặp URL và gộp kết quả.",
        "",
        "### 3. Cơ chế Tự phục hồi & Tiết kiệm Credit:",
        "- **Round-Robin nội bộ**: Tự động xoay vòng key trong cùng một công cụ để phân tán tải đều, thử đủ key trước khi failover.",
        "- **Empty-Result Fast-Jump (HTTP 204)**: Nếu công cụ trả về 0 kết quả, không phạt key và nhảy ngay sang công cụ tiếp theo.",
        "- **Cooldown phân tầng**: Hết quota/sai key (`401/402/403/432/433`) cách ly 3600s; Rate limit (`429`) cách ly 60s; Lỗi mạng (`5xx`) cách ly 30s.",
    ]
    return "\n".join(report)
