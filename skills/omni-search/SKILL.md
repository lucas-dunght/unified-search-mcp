---
name: omni-search
description: "Global Cross-Domain Multi-Signal Search Skill backed by unified-search MCP Pool (Tavily + Exa + Linkup) with 10 Intent Classification, Evidence Processing, Conflict Detection, and PTC Context Windowing."
when_to_use: "Use when an agent needs to perform intelligent web search, fact-checking, technical lookup, market intelligence or URL extraction with cross-signal verification."
category: tool
keywords: [search, web-search, multi-signal, tavily, exa, linkup, fact-check, evidence, verification]
license: MIT
metadata:
  author: Unified Search Contributors
  version: "2.0.0"
---

# `omni-search` · Cross-Domain Multi-Signal Search Skill

`omni-search` connects AI agents to the `unified-search` MCP proxy (Tavily + Exa + Linkup key pools) with automatic round-robin load balancing, tiered cooldowns, and weighted intent routing.

---

## 1. 10 Search Intents

| Intent | Description | Primary Provider |
| :--- | :--- | :--- |
| `factual` | Definitions, facts, general Q&A | Tavily (Answer) |
| `news_realtime` | Breaking news, real-time prices, today's events | Tavily (Realtime) |
| `code_tech` | Programming, GitHub repos, APIs, SDKs, tracebacks | Exa (Code / Auto) |
| `academic` | Research papers, arXiv, whitepapers, SOTA | Exa (Research Paper) |
| `market_competitor` | Market share, competitors, startups, funding rounds | Exa (Market) -> Linkup |
| `deep_synthesis` | Deep-dive analysis, multi-source strategic synthesis | Linkup (Sourced Deep) |
| `legal_compliance` | Laws, decrees, circulars, tax, regulatory compliance | Tavily (General) |
| `tutorial_howto` | Step-by-step guides, installation, workflows | Tavily / Exa |
| `comparison` | Multi-entity comparisons ("X vs Y") | Hybrid (Tavily + Exa) |
| `url_extract` | Direct full-page extraction from a URL | `web_extract` (Tavily/Exa) |

---

## 2. Execution Profiles

1. **`quick` (1-3 sources, < 1.5s):** Fast factual checks, service status, or quick verification.
2. **`balanced` (4-8 sources, < 8s · Default):** Balanced research with cross-source verification.
3. **`deep` (8-15 sources, < 20s):** Deep research with `conflict_detector` and multi-source synthesis.

---

## 3. CLI Usage

After installing the package (`pip install -e .` or `./scripts/install.sh`):

```bash
# 1. Quick lookup
omni-search -q "Python httpx async client timeout" --profile quick

# 2. Deep market research in JSON format
omni-search -q "Enterprise SaaS observability landscape 2026" --profile deep --json

# 3. Inspect pool & round-robin cursor status
omni-search --status

# 4. Deterministic self-test (no API calls)
omni-search --self-test --json
```

---

## 4. Context Protection & Hygiene

- **Tracking parameter removal:** Automatically strips `utm_*`, `fbclid`, `gclid`, and other marketing trackers from returned URLs.
- **PTC context window (~1,200 chars):** Trims long snippets on sentence boundaries to avoid context window bloat.
- **Zero raw-key disk persistence:** Key cooldowns are keyed solely by 16-hex `SHA-256` digests (`0600` file permissions).
