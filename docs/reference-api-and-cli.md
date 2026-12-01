# Reference: API, CLI, MCP Tools, and Configuration

Complete technical reference for `unified-search-mcp` (`v2.0.0`). Every signature, default, constraint, and environment variable matches the implementation in `src/unified_search/`.

---

## 1. MCP Server Tools (`unified-search-mcp`)

The FastMCP stdio server is instantiated as `FastMCP("Unified Search Pool")` in `src/unified_search/mcp_server.py` and runs via console script `unified-search-mcp`.

### `web_search`

```python
async def web_search(
    query: str,
    num_results: int = 5,
    provider: Optional[str] = "auto",
    mode: Optional[str] = "auto",
) -> str
```

| Parameter | Type | Default | Constraints & Accepted Values |
| :--- | :--- | :--- | :--- |
| `query` | `str` | required | Search query or question string. |
| `num_results` | `int` | `5` | Clamped to `[1, 15]` (`max(1, min(int(num_results or 5), 15))`). |
| `provider` | `Optional[str]` | `"auto"` | `"auto"`, `"tavily"`, `"exa"`, `"linkup"` (case-insensitive; `None` or `""` treated as `"auto"`). |
| `mode` | `Optional[str]` | `"auto"` | `"auto"`, `"news"`, `"realtime"`, `"legal"`, `"law"`, `"academic"`, `"paper"`, `"code"`, `"tech"`, `"company"`, `"deep"`, `"analysis"`, `"synthesis"`, `"hybrid"`. |

**Returns:** Formatted Markdown string starting with `### [Nguồn: <PROVIDER> | Định tuyến: <INTENT_LABEL> | Key #<N>]` (or `HYBRID (...)`), followed by bullet items or synthesized answer. Returns a Vietnamese error summary if all keys/providers fail.

### `web_extract`

```python
async def web_extract(url: str) -> str
```

| Parameter | Type | Default | Behavior |
| :--- | :--- | :--- | :--- |
| `url` | `str` | required | Target URL passed to Tavily Extract (`https://api.tavily.com/extract`), with Exa Contents (`https://api.exa.ai/contents`, `maxCharacters=8000`) as fallback. |

**Returns:** Markdown header `### [Nguồn: Tavily Extract (Key #<N>) | <url>]` (or `Exa Contents`) plus extracted text truncated at `25,000` characters.

### `pool_status`

```python
def pool_status() -> str
```

**Returns:** Markdown status report containing:
- Check timestamp and shared state file path (`mgr.state_file`).
- Configured key counts, masked keys (`first4...last4`, or `***` if length `<= 8`), next round-robin pointer (`Key #<N>`), `OK` / error counters, and remaining cooldown seconds per provider.
- Routing matrix and circuit breaker summary.

---

## 2. CLI Reference (`omni-search`)

Entry point: `unified_search.cli:main` (console script `omni-search`).

| Flag | Short | Type | Default | Choices / Constraints | Effect |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `--query` | `-q` | `str` | `""` | Non-empty unless `--self-test` or `--status` is set | Query text or `http(s)://` URL to search or extract. |
| `--profile` | `-p` | `str` | `"balanced"` | `quick`, `balanced`, `deep` | Controls result count and timeout budget. |
| `--intent` | `-i` | `str` | `None` | Any `SearchIntent` string | Overrides auto-detected intent. |
| `--provider` | | `str` | `"auto"` | `auto`, `tavily`, `exa`, `linkup` | Forces a primary search provider. |
| `--mode` | | `str` | `None` | `auto`, `news`, `legal`, `academic`, `code`, `company`, `deep`, `hybrid` | Overrides search mode derived from intent. |
| `--status` | | `bool` | `False` | Flag | Prints `get_pool_status()` and exits `0`. |
| `--dry-run` | | `bool` | `False` | Flag | Runs intent classification and profile resolution without HTTP calls. |
| `--self-test` | | `bool` | `False` | Flag | Runs deterministic offline test suite (`6` intent cases, dry-run, URL sanitizer). |
| `--json` | | `bool` | `False` | Flag | Prints structured JSON output instead of human-readable text. |

### Exit Codes

| Exit Code | Condition |
| :--- | :--- |
| `0` | `--self-test` returns `status == "PASS"`, `--status` succeeds, or query returns `status in ("PASS", "DRY_RUN_OK")`. |
| `1` | `--self-test` fails, neither `--query` nor `--status`/`--self-test` was supplied (`MISSING_QUERY`), or search returns `NO_RESULTS`. |

---

## 3. Python API Reference

Top-level package exports (`unified_search/__init__.py`, `__version__ = "2.0.0"`):

### Core Engine (`unified_search.core`)

```python
async def execute_web_search(
    query: str,
    num_results: int = 5,
    provider: Optional[str] = "auto",
    mode: Optional[str] = "auto",
    *,
    manager: Optional[KeyPoolManager] = None,
    cache: Optional[TTLCache] = None,
) -> str

async def execute_web_extract(
    url: str,
    *,
    manager: Optional[KeyPoolManager] = None,
) -> str

def get_pool_status(
    *,
    manager: Optional[KeyPoolManager] = None,
) -> str
```

Pass custom `KeyPoolManager` or `TTLCache` instances for isolated testing or multi-instance embedding; omit them to use the module-level singletons `pool_mgr` and `search_cache`.

### OmniSearch Engine (`unified_search.omni`)

```python
async def execute_omni_search(
    query: str,
    profile: str = "balanced",
    intent: Optional[str] = None,
    dry_run: bool = False,
    provider: Optional[str] = "auto",
    mode: Optional[str] = None,
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> Dict[str, Any]

def run_omni_search_sync(
    query: str,
    profile: str = "balanced",
    intent: Optional[str] = None,
    dry_run: bool = False,
    provider: Optional[str] = "auto",
    mode: Optional[str] = None,
) -> Dict[str, Any]

def omni_search_self_test() -> Dict[str, Any]
def classify_search_intent(query: str) -> Tuple[str, float]
def sanitize_url(raw_url: str) -> str
def trim_ptc_context(text: str, max_chars: int = 1200) -> str
def detect_conflicts(evidence_items: List[EvidenceItem]) -> List[str]
```

**`EvidenceItem` dataclass fields:**
- `url: str`
- `title: str`
- `snippet: str`
- `provider: str`
- `corroborated: bool = False` (`True` when the same sanitized URL appears `>= 2` times in results)
- `source_rank: int = 1` (`1`-based rank after domain filtering)

**`SearchIntent` constants and default mode mapping (`INTENT_TO_SEARCH_MODE`):**

| `SearchIntent` Constant | String Value | Mapped Search Mode / Handler |
| :--- | :--- | :--- |
| `LEGAL_COMPLIANCE` | `"legal_compliance"` | `"legal"` |
| `NEWS_REALTIME` | `"news_realtime"` | `"news"` |
| `ACADEMIC` | `"academic"` | `"academic"` |
| `CODE_TECH` | `"code_tech"` | `"code"` |
| `MARKET_COMPETITOR` | `"market_competitor"` | `"company"` |
| `DEEP_SYNTHESIS` | `"deep_synthesis"` | `"deep"` |
| `COMPARISON` | `"comparison"` | `"hybrid"` |
| `TUTORIAL_HOWTO` | `"tutorial_howto"` | `"auto"` |
| `FACTUAL` | `"factual"` | `"auto"` |
| `URL_EXTRACT` | `"url_extract"` | Calls `execute_web_extract(url=query.strip())` |

**Stripped URL tracking parameters (`TRACKING_PARAMS`):**
`utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `utm_content`, `fbclid`, `gclid`, `zanpid`, `msclkid`, `mc_eid`, `_hsenc`, `_hsmi`.

### Query Router (`unified_search.router`)

```python
QueryRouter.route(
    query: str,
    manual_provider: Optional[str] = None,
    manual_mode: Optional[str] = None,
) -> Tuple[List[str], str, dict]
```

Returns `(provider_order, intent_label, provider_custom_params)`. Signal weights: `legal` (`4.0`), `academic` (`3.5`), `deep` (`3.2`), `code` (`3.0`), `news` (`2.5`), `company` (`2.5`).

### Pool Manager, Cache & Environment (`unified_search.pool`, `unified_search.env`)

- `KeyPoolManager(state_file: Optional[Path] = None)` (`unified_search.pool`)
- `TTLCache(ttl_seconds: int = 300, max_entries: int = 128)` (`unified_search.pool`)
- `key_id(key: str) -> str`: returns `hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]`
- `get_state_file() -> Path`
- `get_http_client() -> httpx.AsyncClient`: `timeout=25.0` (`connect=8.0`), `max_keepalive_connections=15`, `max_connections=30`, `follow_redirects=True`
- `close_http_client() -> None` (async)
- `load_env_files(force: bool = False) -> None` (`unified_search.env`)
- `scrub_secrets(text: str, secrets: Iterable[str] = ()) -> str` (`unified_search.env`)
- `reset_env_cache() -> None` (`unified_search.env`)

---

## 4. Configuration & Constants

### Environment Variables & Precedence

Variables load from lowest to highest precedence (higher layers override lower layers, while explicit process environment variables always win):

| Precedence | Source | Notes |
| :--- | :--- | :--- |
| `1` (highest) | Process environment | Set by shell, Docker, CI, or MCP client `"env"` block. |
| `2` | `UNIFIED_SEARCH_ENV_FILE` | Custom `.env` path; supports `~` expansion. |
| `3` | `./.env` | File in current working directory (gitignored). |
| `4` (lowest) | `~/.mcp_env` | Home-directory env file; skipped if `UNIFIED_SEARCH_DISABLE_HOME_ENV=1`. |

| Variable | Type | Purpose |
| :--- | :--- | :--- |
| `TAVILY_KEY_POOL` | Comma-separated `str` | Primary Tavily key pool (`key1,key2,...`). |
| `EXA_KEY_POOL` | Comma-separated `str` | Primary Exa key pool. |
| `LINKUP_KEY_POOL` | Comma-separated `str` | Primary Linkup key pool. |
| `TAVILY_API_KEY` | `str` | Single-key fallback when `TAVILY_KEY_POOL` is empty. |
| `EXA_API_KEY` | `str` | Single-key fallback when `EXA_KEY_POOL` is empty. |
| `LINKUP_API_KEY` | `str` | Single-key fallback when `LINKUP_KEY_POOL` is empty. |
| `UNIFIED_SEARCH_ENV_FILE` | Path `str` | Optional custom env file path (parsed with `KEY=VAL` or `export KEY=VAL`). |
| `UNIFIED_SEARCH_STATE_FILE` | Path `str` | Overrides default `$TMPDIR/unified_search_pool_state.json`. |
| `UNIFIED_SEARCH_DISABLE_HOME_ENV` | `"1"` or `"0"` | Set `"1"` to ignore `~/.mcp_env` (recommended in tests/CI). |

### Execution Profiles (`PROFILES_CONFIG`)

| Profile | `max_results` | `search_depth` | `fanout` | `timeout_seconds` |
| :--- | :--- | :--- | :--- | :--- |
| `quick` | `3` | `"basic"` | `1` | `5` |
| `balanced` | `6` | `"basic"` | `2` | `12` |
| `deep` | `10` | `"advanced"` | `3` | `25` |

### Circuit Breaker & Cache Constants (`unified_search.pool`)

| Constant | Value | Trigger |
| :--- | :--- | :--- |
| `COOLDOWN_QUOTA_SECONDS` | `3600` (1 hour) | HTTP `401`, `402`, `403`, `432`, `433` |
| `COOLDOWN_RATELIMIT_SECONDS` | `60` (1 minute) | HTTP `429` |
| `COOLDOWN_TRANSIENT_SECONDS` | `30` (30 seconds) | HTTP `5xx` or `httpx.TimeoutException` |
| `CACHE_TTL_SECONDS` | `300` (5 minutes) | In-memory `TTLCache` per normalized query key (`max_entries=128`) |

---

## 5. Runnable Examples

### CLI Verification (No API Keys Required)

```bash
.venv/bin/omni-search --self-test --json
.venv/bin/omni-search -q "Python httpx async timeout" --dry-run --json
.venv/bin/omni-search --status
```

### Python Embedding

```python
import asyncio
from unified_search import execute_web_search, get_pool_status

print(get_pool_status())

# Requires at least one configured API key in .env / ~/.mcp_env / process env
result = asyncio.run(
    execute_web_search("FastMCP Python tool decorator", num_results=5, mode="code")
)
print(result)
```

---

## 6. Related

- Tutorial: [Getting Started with unified-search-mcp](tutorial-getting-started.md)
- How-to: [How to Configure Key Pools, Debug Routing, and Audit Secrets](howto-operate-and-extend.md)
- Explanation: [Architecture & Design Decisions](explanation-architecture.md)
- Multi-Client Setup: [Setup & Multi-Client Configuration Guide](SETUP.md)
- Vietnamese Guide: [Hướng Dẫn Nhanh & Bảng Tra Cứu Tiếng Việt](huong-dan-nhanh-vi.md)
