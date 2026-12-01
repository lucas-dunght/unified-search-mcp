"""Weighted multi-signal query router with anti-hijacking rules."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple


class QueryRouter:
    """Analyze multi-signal query features using weighted scoring and anti-hijacking rules."""

    # 1. Legal / Regulatory / Administrative signals (Vietnamese + general)
    RE_LEGAL_VN = re.compile(
        r"\b(luật|nghị định|thông tư|quy định|bộ luật|pháp luật|điều khoản|bảo hiểm xã hội|bhxh|"
        r"bhyt|bhtn|thuế thu nhập|thuế gtgt|vat|quyết toán thuế|bảng lương|lương cơ sở|"
        r"lương tối thiểu|mức phạt|xử phạt|thủ tục|hồ sơ|công văn|chính phủ|quốc hội|"
        r"bộ lao động|bộ tài chính|đóng bảo hiểm|người lao động|hợp đồng lao động)\b",
        re.IGNORECASE,
    )

    # 2. Breaking news / Realtime prices
    RE_BREAKING_NEWS = re.compile(
        r"\b(hôm nay|ngày mai|tin tức|thời sự|thời tiết|mới nhất|vừa mới|vừa qua|giá vàng|"
        r"chứng khoán|vn-index|vnindex|tỷ giá|ngoại tệ|giá xăng|giá dầu|lịch thi đấu|"
        r"kết quả bóng đá|breaking news|latest news|weather today|stock price|gold price|"
        r"exchange rate|current price)\b",
        re.IGNORECASE,
    )

    # 3. Academic / Research papers
    RE_ACADEMIC = re.compile(
        r"\b(arxiv|research paper|scientific paper|whitepaper|luận án|luận văn|bài báo khoa học|"
        r"hội thảo khoa học|peer-reviewed|journal|ieee|acm|neurips|icml|iclr|cvpr|"
        r"state of the art|sota|literature review|doi:|citation|abstract)\b",
        re.IGNORECASE,
    )

    # 4. Code & Tech docs
    RE_CODE_TECH = re.compile(
        r"\b(github|gitlab|git repo|repository|source code|mã nguồn|python|javascript|typescript|"
        r"golang|rust|c\+\+|java|swift|kotlin|fastapi|nextjs|react|vue|svelte|tailwind|"
        r"sdk|api|npm|pypi|cargo|package|library|framework|thuật toán|algorithm|data structure|"
        r"exception|stack trace|traceback|error code|segfault|dockerfile|docker compose|"
        r"kubernetes|k8s|terraform|mcp server|fastmcp|langchain|llamaindex|pytorch|tensorflow)\b",
        re.IGNORECASE,
    )

    # 5. Explicit GitHub repository search
    RE_GITHUB_EXPLICIT = re.compile(
        r"\b(github|github\.com|git repo|open source repo|mã nguồn mở trên github)\b",
        re.IGNORECASE,
    )

    # 6. Company / Startup / Market intelligence
    RE_COMPANY_STARTUP = re.compile(
        r"\b(startup|start-up|venture capital|series a|series b|series c|seed round|funding round|"
        r"gọi vốn|nhà sáng lập|co-founder|founder of|crunchbase|pitchbook|y combinator|"
        r"đối thủ cạnh tranh|competitors of|market landscape|b2b saas|unicorn|kỳ lân công nghệ|"
        r"hồ sơ doanh nghiệp|company profile)\b",
        re.IGNORECASE,
    )

    # 7. Deep synthesis / multi-source analysis
    RE_DEEP_SYNTHESIS = re.compile(
        r"\b(tìm hiểu sâu|phân tích toàn diện|tổng hợp chi tiết|deep dive|comprehensive analysis|"
        r"in-depth analysis|detailed comparison|so sánh toàn diện|so sánh chi tiết|"
        r"đánh giá chuyên sâu|báo cáo phân tích|báo cáo tổng hợp|chiến lược toàn diện|"
        r"nghiên cứu thị trường chuyên sâu)\b",
        re.IGNORECASE,
    )

    @classmethod
    def route(
        cls,
        query: str,
        manual_provider: Optional[str] = None,
        manual_mode: Optional[str] = None,
    ) -> Tuple[List[str], str, dict]:
        """Return (provider_order, intent_label, provider_custom_params)."""
        q = query.strip()
        q_lower = q.lower()

        # 1. Explicit provider override
        if manual_provider and manual_provider.lower() in ("tavily", "exa", "linkup"):
            primary = manual_provider.lower()
            others = [p for p in ["tavily", "exa", "linkup"] if p != primary]
            return (
                [primary] + others,
                f"Thủ công chỉ định ({primary.upper()})",
                cls._default_params(q_lower),
            )

        # 2. Explicit mode override
        if manual_mode:
            m = manual_mode.lower()
            if m in ("academic", "paper"):
                return (
                    ["exa", "linkup", "tavily"],
                    "Nghiên cứu học thuật (Exa #1 - Paper)",
                    {
                        "exa": {"category": "research paper", "search_type": "auto"},
                        "tavily": {"topic": "general", "include_answer": True, "search_depth": "advanced"},
                        "linkup": {"depth": "standard", "output_type": "searchResults"},
                    },
                )
            if m in ("code", "tech"):
                cat = "github" if cls.RE_GITHUB_EXPLICIT.search(q_lower) else None
                return (
                    ["exa", "tavily", "linkup"],
                    "Lập trình & Kỹ thuật (Exa #1 - Code/Tech)",
                    {
                        "exa": {"category": cat, "search_type": "auto"},
                        "tavily": {"topic": "general", "include_answer": False, "search_depth": "basic"},
                        "linkup": {"depth": "standard", "output_type": "searchResults"},
                    },
                )
            if m == "company":
                return (
                    ["exa", "linkup", "tavily"],
                    "Doanh nghiệp & Startup (Exa #1 - Company)",
                    {
                        "exa": {"category": "company", "search_type": "auto"},
                        "linkup": {"depth": "standard", "output_type": "searchResults"},
                        "tavily": {"topic": "general", "include_answer": True},
                    },
                )
            if m in ("news", "realtime"):
                return (
                    ["tavily", "linkup", "exa"],
                    "Thời sự & Tin tức (Tavily #1 - News)",
                    {
                        "tavily": {"topic": "news", "include_answer": True, "search_depth": "basic"},
                        "linkup": {"depth": "standard", "output_type": "searchResults"},
                        "exa": {"category": "news", "search_type": "auto"},
                    },
                )
            if m in ("legal", "law"):
                return (
                    ["tavily", "linkup", "exa"],
                    "Pháp lý & Quy định (Tavily #1 - Legal RAG)",
                    {
                        "tavily": {"topic": "general", "include_answer": True, "search_depth": "advanced"},
                        "linkup": {"depth": "standard", "output_type": "searchResults"},
                        "exa": {"category": None, "search_type": "auto"},
                    },
                )
            if m in ("deep", "analysis", "synthesis"):
                return (
                    ["linkup", "exa", "tavily"],
                    "Nghiên cứu chuyên sâu (Linkup #1 - Sourced Answer)",
                    {
                        "linkup": {"depth": "standard", "output_type": "sourcedAnswer"},
                        "exa": {"category": None, "search_type": "auto"},
                        "tavily": {"topic": "general", "include_answer": True, "search_depth": "advanced"},
                    },
                )

        # 3. Multi-Signal Weighted Scoring
        legal_hits = len(cls.RE_LEGAL_VN.findall(q_lower))
        news_hits = len(cls.RE_BREAKING_NEWS.findall(q_lower))
        academic_hits = len(cls.RE_ACADEMIC.findall(q_lower))
        code_hits = len(cls.RE_CODE_TECH.findall(q_lower))
        company_hits = len(cls.RE_COMPANY_STARTUP.findall(q_lower))
        deep_hits = len(cls.RE_DEEP_SYNTHESIS.findall(q_lower))

        scores = {
            "legal": legal_hits * 4.0,
            "academic": academic_hits * 3.5,
            "code": code_hits * 3.0,
            "deep": deep_hits * 3.2,
            "news": news_hits * 2.5,
            "company": company_hits * 2.5,
        }

        # Anti-hijacking rules
        if legal_hits > 0:
            scores["company"] = 0
            if news_hits > 0:
                scores["legal"] += 2.0

        if news_hits > 0 and company_hits > 0:
            scores["news"] += 2.0

        best_intent = max(scores, key=lambda k: scores[k])
        best_score = scores[best_intent]

        if best_score <= 0:
            return (
                ["tavily", "exa", "linkup"],
                "Tìm kiếm tổng quát (Tavily #1 - Fact RAG)",
                cls._default_params(q_lower),
            )

        if best_intent == "legal":
            return (
                ["tavily", "linkup", "exa"],
                "Pháp lý & Quy định chính sách (Tavily #1 - Legal/Policy RAG)",
                {
                    "tavily": {"topic": "general", "include_answer": True, "search_depth": "basic"},
                    "linkup": {"depth": "standard", "output_type": "searchResults"},
                    "exa": {"category": None, "search_type": "auto"},
                },
            )

        if best_intent == "news":
            is_vn_realtime = bool(
                re.search(r"(giá vàng|tỷ giá|thời tiết|giá xăng|chứng khoán|hôm nay|mới nhất)", q_lower)
            )
            tavily_topic = "general" if is_vn_realtime else "news"
            return (
                ["tavily", "linkup", "exa"],
                "Thời sự & Dữ liệu thời gian thực (Tavily #1 - Realtime)",
                {
                    "tavily": {"topic": tavily_topic, "include_answer": True, "search_depth": "basic"},
                    "linkup": {"depth": "standard", "output_type": "searchResults"},
                    "exa": {"category": None, "search_type": "auto"},
                },
            )

        if best_intent == "academic":
            return (
                ["exa", "linkup", "tavily"],
                "Học thuật & Bài báo khoa học (Exa #1 - Research Paper)",
                {
                    "exa": {"category": "research paper", "search_type": "auto"},
                    "linkup": {"depth": "standard", "output_type": "searchResults"},
                    "tavily": {"topic": "general", "include_answer": True, "search_depth": "basic"},
                },
            )

        if best_intent == "code":
            cat = "github" if cls.RE_GITHUB_EXPLICIT.search(q_lower) else None
            return (
                ["exa", "tavily", "linkup"],
                "Lập trình & Tài liệu kỹ thuật (Exa #1 - Code/Docs)",
                {
                    "exa": {"category": cat, "search_type": "auto"},
                    "tavily": {"topic": "general", "include_answer": False, "search_depth": "basic"},
                    "linkup": {"depth": "standard", "output_type": "searchResults"},
                },
            )

        if best_intent == "company":
            has_vn_chars = bool(
                re.search(
                    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
                    q_lower,
                )
            )
            cat = None if has_vn_chars else "company"
            return (
                ["exa", "linkup", "tavily"],
                "Doanh nghiệp & Thị trường Startup (Exa #1 - Market Intelligence)",
                {
                    "exa": {"category": cat, "search_type": "auto"},
                    "linkup": {"depth": "standard", "output_type": "searchResults"},
                    "tavily": {"topic": "general", "include_answer": True, "search_depth": "basic"},
                },
            )

        if best_intent == "deep":
            return (
                ["linkup", "exa", "tavily"],
                "Tổng hợp & Phân tích chuyên sâu (Linkup #1 - Deep Synthesis)",
                {
                    "linkup": {"depth": "standard", "output_type": "sourcedAnswer"},
                    "exa": {"category": None, "search_type": "auto"},
                    "tavily": {"topic": "general", "include_answer": True, "search_depth": "advanced"},
                },
            )

        return (
            ["tavily", "exa", "linkup"],
            "Tìm kiếm tổng quát (Tavily #1 - Fact RAG)",
            cls._default_params(q_lower),
        )

    @staticmethod
    def _default_params(q_lower: str) -> dict:
        return {
            "tavily": {"topic": "general", "include_answer": True, "search_depth": "basic"},
            "exa": {"category": None, "search_type": "auto"},
            "linkup": {"depth": "standard", "output_type": "searchResults"},
        }
