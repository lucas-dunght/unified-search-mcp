# Getting Started with unified-search-mcp

In this tutorial, you will install `unified-search-mcp` in an isolated Python virtual environment, verify intent routing locally without spending API credits, configure your first key pool safely in `.env`, run a live search, and connect the MCP server to an AI client.

---

## What You'll Need

- **Python `>= 3.10`** (`uv` recommended, or standard `python3` + `venv`)
- **Git**
- At least one free or paid API key from **Tavily**, **Exa**, or **Linkup** (optional for Steps 1 and 2; required for Step 4)

---

## Step 1: Clone and Install in a Clean Virtual Environment

Clone the repository (or enter your local checkout) and run the installer script:

```bash
cd unified-search-mcp
chmod +x scripts/install.sh
./scripts/install.sh
```

On Windows PowerShell, run `.\scripts\install.ps1` instead.

The script creates `.venv`, installs `unified-search-mcp` and `omni-search` in editable mode, copies `.env.example` to a gitignored `.env` file (`chmod 600`), and prints ready-to-paste JSON/TOML snippets for your MCP clients.

---

## Step 2: Run the Self-Test and Dry-Run Router

Before adding any API keys, run the deterministic self-test and a dry-run query to see the intent router working immediately:

```bash
UNIFIED_SEARCH_DISABLE_HOME_ENV=1 .venv/bin/omni-search --self-test --json
```

You should see:

```json
{
  "status": "PASS",
  "skill": "omni-search",
  "tests": 6,
  "intents_accuracy": "6/6",
  "dry_run_verified": true,
  "url_sanitizer_verified": true,
  "elapsed_ms": 0.47
}
```

Now test how `omni-search` classifies a technical query without making any HTTP requests:

```bash
UNIFIED_SEARCH_DISABLE_HOME_ENV=1 .venv/bin/omni-search -q "Python httpx async timeout" --dry-run --json
```

You should see `"status": "DRY_RUN_OK"`, `"intent": "code_tech"`, and `"mode": "code"`.

---

## Step 3: Add Your API Keys Safely in `.env`

Open `.env` (already ignored by `.gitignore`) and replace the placeholder values with your real keys:

```bash
TAVILY_KEY_POOL=tvly-your-key-1-here
EXA_KEY_POOL=exa-your-key-1-here
LINKUP_KEY_POOL=linkup-your-key-1-here
```

You only need keys for the providers you have. Verify that `omni-search` detects your pool and masks every key cleanly:

```bash
.venv/bin/omni-search --status
```

You will see a status report listing your configured key count per provider, masked values (such as `tvly...abcd`), and the `Key #1` round-robin pointer.

---

## Step 4: Run Your First Live Search

Run a quick search using the CLI:

```bash
.venv/bin/omni-search -q "FastMCP Python tool decorator" --profile quick
```

You will see the selected provider and routing label in the header (for example `### [Nguồn: EXA | Định tuyến: Lập trình & Tài liệu kỹ thuật (Exa #1 - Code/Docs) | Key #1]`), followed by cleaned URLs and snippets.

Try a hybrid comparison search that queries two providers in parallel and deduplicates matching URLs:

```bash
.venv/bin/omni-search -q "PostgreSQL vs MySQL concurrency" --mode hybrid --profile balanced
```

---

## Step 5: Connect the MCP Server to Your AI Client

Add the MCP server binary printed by `./scripts/install.sh` to your client configuration.

**For Claude Code CLI:**

```bash
claude mcp add unified-search "/path/to/unified-search-mcp/.venv/bin/unified-search-mcp"
```

**For Claude Desktop, Cursor, Antigravity, or Gemini CLI:**

```json
{
  "mcpServers": {
    "unified-search": {
      "command": "/path/to/unified-search-mcp/.venv/bin/unified-search-mcp",
      "args": []
    }
  }
}
```

Restart your client and ask your agent to call `pool_status` or `web_search`.

---

## What You Built

You now have:
- A local, multi-provider search MCP server (`unified-search-mcp`) exposing `web_search`, `web_extract`, and `pool_status`.
- A terminal research CLI (`omni-search`) with 10-intent classification and tracking-parameter removal.
- Key rotation and SHA-256 hashed cooldown persistence that keeps raw API keys out of Git and temp files.

### Next Steps

- Multi-client paths (Zed, OpenCode, Hermes, Codex, Windows): [Setup & Multi-Client Configuration Guide](SETUP.md)
- Complete signatures, flags, and constants: [Reference: API, CLI, MCP Tools, and Configuration](reference-api-and-cli.md)
- Day-to-day operations & secret audits: [How to Configure Key Pools, Debug Routing, and Audit Secrets](howto-operate-and-extend.md)
- Routing & circuit-breaker design rationale: [Architecture & Design Decisions](explanation-architecture.md)
- Vietnamese quick guide: [Hướng Dẫn Nhanh & Bảng Tra Cứu Tiếng Việt](huong-dan-nhanh-vi.md)
