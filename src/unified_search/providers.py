"""Async provider clients (Tavily, Exa, Linkup), failover runner, and URL deduplication."""

from __future__ import annotations

import logging
import re
from typing import List, Optional, Tuple
from urllib.parse import urlparse, urlunparse

import httpx

from unified_search.env import scrub_secrets
from unified_search.pool import KeyPoolManager, get_http_client, pool_mgr

logger = logging.getLogger("unified-search")


async def search_tavily(
    query: str,
    key: str,
    num_results: int = 5,
    topic: str = "general",
    include_answer: bool = True,
    search_depth: str = "basic",
) -> Tuple[bool, str, int]:
    """Search via Tavily Search API."""
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": key,
        "query": query,
        "search_depth": search_depth,
        "max_results": num_results,
        "topic": topic,
        "include_answer": include_answer,
    }
    try:
        client = get_http_client()
        resp = await client.post(url, json=payload, timeout=12.0)
        if resp.status_code != 200:
            return False, scrub_secrets(resp.text, [key]), resp.status_code
        data = resp.json()

        output_lines: List[str] = []
        if data.get("answer"):
            output_lines.append(f"💡 **Tóm tắt trực tiếp (Tavily AI):**\n{data['answer']}\n")

        results: List[str] = []
        for r in data.get("results", []):
            title = (r.get("title") or "No title").strip()
            u = (r.get("url") or "").strip()
            content = (r.get("content") or "").strip()
            results.append(f"- [{title}]({u})\n  {content}")

        if results:
            output_lines.append("\n\n".join(results))
        elif not output_lines:
            return False, "EMPTY_RESULTS", 204

        return True, "\n".join(output_lines), 200
    except httpx.TimeoutException:
        return False, "Timeout connecting to Tavily API", 504
    except Exception as exc:
        return False, scrub_secrets(str(exc), [key]), 500


async def search_exa(
    query: str,
    key: str,
    num_results: int = 5,
    category: Optional[str] = None,
    search_type: str = "auto",
) -> Tuple[bool, str, int]:
    """Search via Exa Search API."""
    url = "https://api.exa.ai/search"
    headers = {
        "x-api-key": key,
        "Content-Type": "application/json",
    }
    payload = {
        "query": query,
        "numResults": num_results,
        "type": search_type,
        "contents": {
            "text": {
                "maxCharacters": 1000,
            }
        },
    }
    if category:
        payload["category"] = category

    try:
        client = get_http_client()
        resp = await client.post(url, json=payload, headers=headers, timeout=14.0)
        if resp.status_code != 200:
            return False, scrub_secrets(resp.text, [key]), resp.status_code
        data = resp.json()
        results: List[str] = []
        for r in data.get("results", []):
            title = (r.get("title") or "No title").strip()
            u = (r.get("url") or "").strip()
            text = (r.get("text") or "").strip()
            text = re.sub(r"\s+", " ", text)[:600]
            results.append(f"- [{title}]({u})\n  {text}")
        if not results:
            return False, "EMPTY_RESULTS", 204
        return True, "\n\n".join(results), 200
    except httpx.TimeoutException:
        return False, "Timeout connecting to Exa API", 504
    except Exception as exc:
        return False, scrub_secrets(str(exc), [key]), 500


async def search_linkup(
    query: str,
    key: str,
    num_results: int = 5,
    depth: str = "standard",
    output_type: str = "searchResults",
) -> Tuple[bool, str, int]:
    """Search via Linkup API."""
    url = "https://api.linkup.so/v1/search"
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    payload = {
        "q": query,
        "depth": depth,
        "outputType": output_type,
    }
    timeout_sec = 25.0 if (depth == "deep" or output_type == "sourcedAnswer") else 14.0
    try:
        client = get_http_client()
        resp = await client.post(url, headers=headers, json=payload, timeout=timeout_sec)
        if resp.status_code != 200:
            return False, scrub_secrets(resp.text, [key]), resp.status_code
        data = resp.json()

        if data.get("answer"):
            lines = [f"💡 **Phân tích tổng hợp (Linkup Deep Synthesis):**\n{data['answer']}\n"]
            sources = data.get("sources", [])
            if sources:
                lines.append("**Nguồn tham khảo trích dẫn:**")
                for s in sources[:num_results]:
                    name = (s.get("name") or s.get("title") or "Nguồn web").strip()
                    u = (s.get("url") or "").strip()
                    snippet = (s.get("snippet") or s.get("content") or "").strip()
                    if snippet:
                        snippet = re.sub(r"\s+", " ", snippet)[:350]
                        lines.append(f"- [{name}]({u})\n  {snippet}")
                    else:
                        lines.append(f"- [{name}]({u})")
            return True, "\n".join(lines), 200

        results: List[str] = []
        for r in data.get("results", [])[:num_results]:
            name = (r.get("name") or r.get("title") or "No title").strip()
            u = (r.get("url") or "").strip()
            content = (r.get("content") or "").strip()
            results.append(f"- [{name}]({u})\n  {content}")

        if not results:
            return False, "EMPTY_RESULTS", 204
        return True, "\n\n".join(results), 200
    except httpx.TimeoutException:
        return False, "Timeout connecting to Linkup API", 504
    except Exception as exc:
        return False, scrub_secrets(str(exc), [key]), 500


async def extract_tavily(url: str, key: str) -> Tuple[bool, str, int]:
    """Extract raw web content using Tavily Extract API."""
    try:
        client = get_http_client()
        resp = await client.post(
            "https://api.tavily.com/extract",
            json={"api_key": key, "urls": [url]},
            timeout=15.0,
        )
        if resp.status_code != 200:
            return False, scrub_secrets(resp.text, [key]), resp.status_code
        data = resp.json()
        results = data.get("results", [])
        if results and results[0].get("raw_content"):
            return True, results[0]["raw_content"], 200
        return False, "EMPTY_RESULTS", 204
    except httpx.TimeoutException:
        return False, "Timeout connecting to Tavily Extract API", 504
    except Exception as exc:
        return False, scrub_secrets(str(exc), [key]), 500


async def extract_exa(url: str, key: str) -> Tuple[bool, str, int]:
    """Extract raw web content using Exa Contents API."""
    try:
        client = get_http_client()
        headers = {"x-api-key": key, "Content-Type": "application/json"}
        resp = await client.post(
            "https://api.exa.ai/contents",
            json={"urls": [url], "text": {"maxCharacters": 8000}},
            headers=headers,
            timeout=15.0,
        )
        if resp.status_code != 200:
            return False, scrub_secrets(resp.text, [key]), resp.status_code
        data = resp.json()
        results = data.get("results", [])
        if results and results[0].get("text"):
            return True, results[0]["text"], 200
        return False, "EMPTY_RESULTS", 204
    except httpx.TimeoutException:
        return False, "Timeout connecting to Exa Contents API", 504
    except Exception as exc:
        return False, scrub_secrets(str(exc), [key]), 500


async def _execute_single_provider(
    provider_name: str,
    query: str,
    num_results: int,
    custom_cfg: dict,
    errors_out: List[str],
    manager: Optional[KeyPoolManager] = None,
) -> Optional[Tuple[str, int, str]]:
    """Execute search on a single provider with intra-provider key round-robin."""
    mgr = manager or pool_mgr
    ordered_keys = mgr.get_ordered_keys(provider_name)
    if not ordered_keys:
        errors_out.append(f"{provider_name.capitalize()}: Chưa cấu hình key nào.")
        return None

    for idx, key in ordered_keys:
        if mgr.is_cooled_down(key):
            continue

        success = False
        content = ""
        status = 500

        if provider_name == "tavily":
            success, content, status = await search_tavily(
                query,
                key,
                num_results,
                topic=custom_cfg.get("topic", "general"),
                include_answer=custom_cfg.get("include_answer", True),
                search_depth=custom_cfg.get("search_depth", "basic"),
            )
        elif provider_name == "exa":
            success, content, status = await search_exa(
                query,
                key,
                num_results,
                category=custom_cfg.get("category", None),
                search_type=custom_cfg.get("search_type", "auto"),
            )
        elif provider_name == "linkup":
            success, content, status = await search_linkup(
                query,
                key,
                num_results,
                depth=custom_cfg.get("depth", "standard"),
                output_type=custom_cfg.get("output_type", "searchResults"),
            )

        if success:
            mgr.record_success(provider_name, key)
            return provider_name, idx, content

        if status == 204:
            logger.info(
                "[%s] Key #%d returned 0 results -> Jumping immediately to next provider.",
                provider_name.upper(),
                idx,
            )
            errors_out.append(f"{provider_name.capitalize()} #{idx}: 0 kết quả phù hợp (Empty).")
            break

        mgr.mark_failure(provider_name, key, status, content)
        safe_content = scrub_secrets(content, [key])
        errors_out.append(f"{provider_name.capitalize()} #{idx} (HTTP {status}): {safe_content[:80]}")

    return None


def _normalize_url(u: str) -> str:
    try:
        p = urlparse(u.strip().lower())
        clean_path = p.path.rstrip("/")
        return urlunparse((p.scheme, p.netloc.replace("www.", ""), clean_path, "", "", ""))
    except Exception:
        return u.strip().lower()


def _deduplicate_markdown_blocks(blocks: List[str]) -> str:
    """Deduplicate result items sharing the same normalized URL in Hybrid mode."""
    seen_urls = set()
    merged_lines: List[str] = []
    url_pattern = re.compile(r"^- \[.*?\]\((https?://[^\)]+)\)")

    for block in blocks:
        for chunk in block.split("\n\n"):
            chunk = chunk.strip()
            if not chunk:
                continue
            m = url_pattern.match(chunk)
            if m:
                norm_u = _normalize_url(m.group(1))
                if norm_u in seen_urls:
                    continue
                seen_urls.add(norm_u)
            merged_lines.append(chunk)

    return "\n\n".join(merged_lines)
