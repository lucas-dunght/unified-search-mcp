# Setup & Multi-Client Configuration Guide (`unified-search-mcp`)

Cross-platform deployment guide for **macOS**, **Ubuntu / Debian Linux**, and **Windows** across popular MCP clients.

---

## 1. Environment Precedence & API Key Pools

`unified-search-mcp` never stores credentials in source files. At runtime it loads variables in the following precedence order (highest to lowest):

1. **Process Environment Variables** (set via shell, Docker, or MCP client `"env"` block).
2. **`UNIFIED_SEARCH_ENV_FILE`** (custom path if set).
3. **Project-local `./.env`** (gitignored).
4. **`~/.mcp_env`** (or `%USERPROFILE%\.mcp_env` on Windows; disable with `UNIFIED_SEARCH_DISABLE_HOME_ENV=1`).

### Example `.env` or `~/.mcp_env`

```bash
# Comma-separated key pools (1..N keys per provider)
export TAVILY_KEY_POOL="tvly-your-key-1-here,tvly-your-key-2-here"
export EXA_KEY_POOL="exa-your-key-1-here,exa-your-key-2-here"
export LINKUP_KEY_POOL="linkup-your-key-1-here,linkup-your-key-2-here"
```

Single-key variables (`TAVILY_API_KEY`, `EXA_API_KEY`, `LINKUP_API_KEY`) are also supported as fallbacks if `*_KEY_POOL` is empty.

On macOS/Linux, lock file permissions to owner-only:

```bash
chmod 600 ~/.mcp_env   # or chmod 600 .env
```

---

## 2. Automated Installation

### macOS & Linux

```bash
chmod +x scripts/install.sh
./scripts/install.sh
```

### Windows (PowerShell)

```powershell
.\scripts\install.ps1
```

Both scripts create `.venv`, install `unified-search-mcp` in editable mode, copy `.env.example` to `.env` if missing, and print ready-to-paste snippets containing your exact binary path.

---

## 3. Manual Installation (Python >= 3.10)

### macOS & Linux

```bash
cd /path/to/unified-search-mcp
uv venv .venv --python 3.12 || python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

### Windows (PowerShell)

```powershell
cd C:\path\to\unified-search-mcp
python -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[dev]"
```

---

## 4. Client Configuration Matrix

Replace `<MCP_BIN>` with:
- macOS / Linux: `/path/to/unified-search-mcp/.venv/bin/unified-search-mcp`
- Windows (JSON escaped): `C:\\path\\to\\unified-search-mcp\\.venv\\Scripts\\unified-search-mcp.exe`

| Client | Config File Path (macOS / Linux) | Windows Path |
| :--- | :--- | :--- |
| **Claude Desktop** | `~/Library/Application Support/Claude/claude_desktop_config.json` / `~/.config/Claude/claude_desktop_config.json` | `%APPDATA%\Claude\claude_desktop_config.json` |
| **Claude Code CLI** | `~/.claude.json` | `%USERPROFILE%\.claude.json` |
| **Antigravity Global** | `~/.gemini/config/mcp_config.json` | `%USERPROFILE%\.gemini\config\mcp_config.json` |
| **Antigravity IDE** | `~/.gemini/antigravity-ide/mcp_config.json` | `%USERPROFILE%\.gemini\antigravity-ide\mcp_config.json` |
| **Gemini CLI** | `~/.gemini/settings.json` | `%USERPROFILE%\.gemini\settings.json` |
| **OpenCode CLI** | `~/.config/opencode/opencode.json` | `%USERPROFILE%\.config\opencode\opencode.json` |
| **OpenAI Codex CLI** | `~/.codex/config.toml` | `%USERPROFILE%\.codex\config.toml` |
| **Hermes Agent** | `~/.hermes/config.yaml` | `%USERPROFILE%\.hermes\config.yaml` |
| **Zed Editor** | `~/.config/zed/settings.json` | `%APPDATA%\Zed\settings.json` |

### Standard JSON (`Claude Desktop`, `Cursor`, `Antigravity`, `Gemini CLI`)

```json
{
  "mcpServers": {
    "unified-search": {
      "command": "<MCP_BIN>",
      "args": []
    }
  }
}
```

### Claude Code CLI

```bash
claude mcp add unified-search "<MCP_BIN>"
```

### Zed Editor

```json
{
  "experimental": {
    "context_servers": {
      "servers": {
        "unified-search": {
          "command": "<MCP_BIN>",
          "args": []
        }
      }
    }
  }
}
```

### OpenCode CLI

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "unified-search": {
      "command": ["<MCP_BIN>"],
      "enabled": true,
      "type": "local"
    }
  }
}
```

### Hermes Agent

```yaml
mcp_servers:
  unified-search:
    command: "<MCP_BIN>"
    args: []
    env: {}
    timeout: 120
    connect_timeout: 30
```

### OpenAI Codex CLI (`~/.codex/config.toml`)

```toml
[mcp_servers.unified-search]
  command = "<MCP_BIN>"
  args = []
  enabled = true
  startup_timeout_sec = 15
  tool_timeout_sec = 120
```

### DeepSeek Harness (`dsh`)

```yaml
- id: mcp-unified-search
  name: "@deepseek-ai/dsh-mcp-client"
  config:
    serverName: unified-search
    transport: stdio
    command: "<MCP_BIN>"
    args: []
    env: {}
```

---

## 5. MCP Tools Reference

1. `web_search(query, num_results=5, provider="auto", mode="auto")`
   - `provider`: `"auto"` | `"tavily"` | `"exa"` | `"linkup"`
   - `mode`: `"auto"` | `"news"` | `"legal"` | `"academic"` | `"code"` | `"company"` | `"deep"` | `"hybrid"`
2. `web_extract(url)`
   - Extracts full page text using Tavily Extract with Exa Contents fallback (truncated safely at 25,000 characters).
3. `pool_status()`
   - Displays masked key inventory, next round-robin pointer, `OK / Error` counts, and remaining cooldown timers.

---

## 6. Verification & Troubleshooting

```bash
# Run unit & security regression tests
.venv/bin/pytest -v

# Check pool status without API calls
.venv/bin/omni-search --status

# Run secret audit before committing
python3 scripts/audit_secrets.py --check-git-history
```

### Resetting Shared Cooldown State

- **macOS / Linux:** `rm -f "${TMPDIR:-/tmp}/unified_search_pool_state.json"`
- **Windows PowerShell:** `Remove-Item "$env:TEMP\unified_search_pool_state.json" -Force -ErrorAction SilentlyContinue`

---

## 7. Related Documentation

- Tutorial: [Getting Started with unified-search-mcp](tutorial-getting-started.md)
- How-to: [How to Configure Key Pools, Debug Routing, and Audit Secrets](howto-operate-and-extend.md)
- Reference: [Reference: API, CLI, MCP Tools, and Configuration](reference-api-and-cli.md)
- Explanation: [Architecture & Design Decisions](explanation-architecture.md)
- Vietnamese Guide: [Hướng Dẫn Nhanh & Bảng Tra Cứu Tiếng Việt](huong-dan-nhanh-vi.md)
- Security Policy: [SECURITY.md](../SECURITY.md)
