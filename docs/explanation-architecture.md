# Architecture & Design Decisions

This document explains why `unified-search-mcp` is structured the way it is, what failure modes it prevents, and what trade-offs its design accepts.

---

## 1. The Problem

AI coding assistants and research agents hit four recurring bottlenecks when wired to a single web-search MCP server:

1. **Single-key exhaustion mid-session:** Free and tiered search APIs enforce strict per-minute rate limits (`HTTP 429`) and monthly credit caps (`HTTP 402` / `432`). A single exhausted key breaks every search tool call until someone edits client config and restarts the IDE.
2. **Provider blind spots:** No single search engine wins across every domain. Tavily excels at factual Q&A, legal text, and Vietnamese policy lookups; Exa excels at academic papers (`arXiv`), GitHub repositories, and company intelligence; Linkup excels at deep multi-source synthesis.
3. **Naive keyword hijacking:** Simple keyword routers misclassify mixed-domain queries. For example, a Vietnamese regulatory question asking about `"quy định đóng BHXH cho công ty"` (social insurance rules for a company) contains the word `"công ty"` (`company`). A naive rule sends it to a startup/company directory instead of legal RAG.
4. **Credential leakage and tight coupling:** Early proxy scripts persisted raw API keys inside `/tmp` JSON state files whenever a key entered cooldown, and coupled core search logic directly to `@mcp.tool()` decorators so CLI tools and Python tests could not import them cleanly.

---

## 2. The Approach

### Layered Package Architecture

`unified-search-mcp` separates transport wrappers (`mcp_server.py`, `cli.py`) from pure Python orchestration (`omni.py`, `core.py`) and provider/pool primitives (`router.py`, `providers.py`, `pool.py`, `env.py`):

```text
  MCP Clients (stdio)                     Terminal / Scripts
         │                                        │
         ▼                                        ▼
  [ mcp_server.py ]                       [ cli.py (omni-search) ]
  @mcp.tool() thin wrappers               argparse + exit codes
         │                                        │
         └──────────────┬─────────────────────────┘
                        ▼
               [ omni.py ] (optional layer)
               10-intent classifier, URL sanitizer,
               PTC context trim, conflict detector
                        │
                        ▼
               [ core.py ] (pure Python async core)
               execute_web_search | execute_web_extract | get_pool_status
                        │
        ┌───────────────┼───────────────────┐
        ▼               ▼                   ▼
  [ router.py ]   [ pool.py ]        [ providers.py ]
  Weighted +      TTLCache (300s)    Tavily / Exa / Linkup
  anti-hijack     KeyPoolManager     HTTP/2 shared client
                  SHA-256 state      HTTP 204 fast-jump
                        │
                        ▼
                   [ env.py ]
             Hot-reload + scrub_secrets()
```

### Weighted Multi-Signal Routing & Anti-Hijacking

`QueryRouter.route()` (`src/unified_search/router.py`) counts matches across six signal families and multiplies each hit count by a domain weight:

```text
  Query ──▶ manual_provider? ──yes──▶ [chosen] + remaining providers
               │ no
               ▼
            manual_mode? ──────yes──▶ mode-specific order & params
               │ no
               ▼
        Score all 6 signals:
          legal    = hits * 4.0      code    = hits * 3.0
          academic = hits * 3.5      news    = hits * 2.5
          deep     = hits * 3.2      company = hits * 2.5
               │
               ▼
        Anti-hijacking rules:
          - if legal_hits > 0: company = 0  (and if news_hits > 0: legal += 2.0)
          - if news_hits > 0 and company_hits > 0: news += 2.0
          - if company wins + Vietnamese diacritics present: exa category=None
```

Zeroing `company` whenever legal signals appear prevents regulatory queries mentioning *"công ty"* or *"doanh nghiệp"* from drifting into startup profiles. Similarly, stripping `category="company"` on Vietnamese market queries keeps Exa from filtering out domestic Vietnamese financial reports.

### Intra-Provider Round-Robin, Fast-Jump & Zero Raw-Key Persistence

```text
  Provider #1 keys: [Key #1, Key #2, ... Key #N] (start at rr_cursor[provider])
         │
         ├── HTTP 200 ──▶ record_success() -> return results (cached 300s)
         ├── HTTP 204 ──▶ EMPTY_RESULTS -> do NOT penalize key -> jump to Provider #2
         └── HTTP 4xx/5xx/Timeout ──▶ mark_failure() -> write sha256(key)[:16] cooldown
                                                       -> try next key in Provider #1
```

---

## 3. Trade-Offs

- **Pure `core.py` + thin `mcp_server.py` over a single decorated script:**
  We chose to extract business logic into `core.py` and keep `mcp_server.py` as a thin `@mcp.tool()` adapter because FastMCP wraps decorated functions into tool objects across major versions. Calling `core.py` directly keeps `omni-search`, unit tests, and MCP tools on one code path. Trade-off: adds one extra module layer (`mcp_server.py` -> `core.py`).
- **Shared JSON state file with `SHA-256[:16]` `key_id()` over an external Redis/SQLite store:**
  We chose a local JSON file (`0600` permissions) keyed by `sha256(key)[:16]` so multiple local agent processes share round-robin cursors and cooldowns with zero external services. Trade-off: state is per-host (not shared across separate machines), and concurrent writes without file locking are last-writer-wins.
- **HTTP 204 fast-jump across providers over retrying remaining keys in the same provider:**
  When a provider returns `200 OK` with zero results (`EMPTY_RESULTS`, normalized to internal status `204`), `_execute_single_provider` breaks immediately to the next provider without cooling down the key. A query that yields zero hits on one engine will usually yield zero hits on another key of that same engine, so retrying 5 more keys wastes credits and latency.
- **Multi-file `mtime` hot-reload over restart-only configuration:**
  `load_env_files()` checks file modification timestamps on every pool lookup while refusing to overwrite explicit process environment variables. Users can rotate exhausted keys in `.env` or `~/.mcp_env` without restarting Claude Desktop or IDE sessions. Trade-off: relies on filesystem `mtime` granularity (1-second resolution on some filesystems).
- **Bounded in-memory `TTLCache(ttl=300, max_entries=128)` over persistent disk caching:**
  Memory-only caching avoids storing potentially sensitive search queries or copyrighted snippets on disk and automatically expires stale results in 5 minutes. Trade-off: cache resets when the stdio process restarts.

---

## 4. Alternatives Considered

- **Leaving `search_pool.py` and `omni_search_core.py` as separate standalone scripts:**
  Rejected during packaging because `omni_search_core.py` called `search_pool.web_search(max_results=..., search_depth=...)`, which did not match `web_search(query, num_results, provider, mode)` and hardcoded a local home path. Unifying both into one Python package eliminated signature drift.
- **Using `python-dotenv` as a runtime dependency for env loading:**
  Rejected to keep `load_env_files()` deterministic with `mtime` tracking, `export KEY=VAL` support, and strict process-env precedence without adding extra runtime parsing quirks.

---

## 5. Related

- Reference: [API, CLI, MCP Tools, and Configuration](reference-api-and-cli.md)
- Tutorial: [Getting Started with unified-search-mcp](tutorial-getting-started.md)
- How-to: [How to Configure Key Pools, Debug Routing, and Audit Secrets](howto-operate-and-extend.md)
- Security Policy: [SECURITY.md](../SECURITY.md)
- Vietnamese Guide: [Hướng Dẫn Nhanh & Bảng Tra Cứu Tiếng Việt](huong-dan-nhanh-vi.md)
