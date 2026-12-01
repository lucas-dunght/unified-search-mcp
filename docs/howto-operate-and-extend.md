# How to Configure Key Pools, Debug Routing, and Audit Secrets

This guide shows you how to operate `unified-search-mcp` day-to-day: rotate API keys without restarting MCP clients, inspect cooldowns, override routing, audit commits for secret leaks, and install the portable Agent Skill.

---

## Prerequisites

- Python `>= 3.10`
- Repository cloned and installed into `.venv` (via `./scripts/install.sh`, `.\scripts\install.ps1`, or `uv pip install -e ".[dev]"`)
- API keys from at least one provider: Tavily, Exa, or Linkup

---

## 1. Configure Multi-Key Pools and Hot-Reload Keys

1. Copy `.env.example` to `.env` (gitignored) and lock file permissions on macOS/Linux:

   ```bash
   cp .env.example .env
   chmod 600 .env
   ```

2. Add comma-separated keys for each provider inside `.env`:

   ```bash
   TAVILY_KEY_POOL=tvly-your-key-1-here,tvly-your-key-2-here
   EXA_KEY_POOL=exa-your-key-1-here,exa-your-key-2-here
   LINKUP_KEY_POOL=linkup-your-key-1-here
   ```

3. To rotate or add a key while an MCP client is already running, save the updated `.env` (or `~/.mcp_env`). `load_env_files()` checks file `mtime` on each key lookup and loads new keys automatically on the next `web_search` or `web_extract` call.

   > Note: If your MCP client config passes keys in its `"env": {...}` block, those process environment variables take precedence over `.env` and `~/.mcp_env`.

---

## 2. Inspect Pool Status and Reset Cooldown State

1. Run the status command to inspect masked keys, the active round-robin pointer, `OK` / error counts, and remaining cooldown seconds:

   ```bash
   .venv/bin/omni-search --status
   ```

   Expected output shows each provider with `Key #1`, masked IDs (`tvly...abcd`), and either `Sẵn sàng` (ready) or remaining cooldown duration (`3600s` for quota/auth errors, `60s` for HTTP `429`, `30s` for `5xx`).

2. If you want to clear all cooldowns and reset round-robin pointers to `Key #1`, delete the temporary state file:

   ```bash
   # macOS / Linux
   rm -f "${TMPDIR:-/tmp}/unified_search_pool_state.json"
   ```

   ```powershell
   # Windows PowerShell
   Remove-Item "$env:TEMP\unified_search_pool_state.json" -Force -ErrorAction SilentlyContinue
   ```

---

## 3. Override Routing, Profile, or Provider

1. Preview how `omni-search` classifies a query without spending API credits using `--dry-run`:

   ```bash
   .venv/bin/omni-search -q "quy định đóng BHXH cho công ty" --dry-run --json
   ```

   Output includes `"intent": "legal_compliance"`, `"mode": "legal"`, and `"status": "DRY_RUN_OK"`.

2. Force a specific provider (`tavily`, `exa`, or `linkup`) or search mode (`auto`, `news`, `legal`, `academic`, `code`, `company`, `deep`, `hybrid`) when needed:

   ```bash
   .venv/bin/omni-search -q "PostgreSQL vs MySQL concurrency" --mode hybrid --profile deep
   .venv/bin/omni-search -q "FastMCP tool annotations" --provider exa --profile quick
   ```

3. Extract full page text from a URL directly by passing the URL as `--query`:

   ```bash
   .venv/bin/omni-search -q "https://example.com/docs" --json
   ```

---

## 4. Audit Secrets and Enable the Pre-Commit Hook

1. Scan the working tree for accidental API keys, `.env` files, or personal macOS `/Users/<name>` paths:

   ```bash
   python3 scripts/audit_secrets.py
   ```

   Expected output: `OK: 0 secret or personal-path findings in working tree.`

2. Scan the full Git commit history before pushing to GitHub:

   ```bash
   python3 scripts/audit_secrets.py --check-git-history
   ```

   Expected output: `OK: 0 secret or personal-path findings in git history.`

3. Install a local Git `pre-commit` hook so every commit automatically runs `audit_secrets.py --staged`:

   ```bash
   cat << 'EOF' > .git/hooks/pre-commit
   #!/usr/bin/env bash
   set -euo pipefail
   python3 scripts/audit_secrets.py --staged
   EOF
   chmod +x .git/hooks/pre-commit
   ```

---

## 5. Install the Portable Agent Skill

Copy `skills/omni-search/` into your agent's global skills folder so agents automatically discover the 10-intent matrix and CLI flags:

```bash
# Antigravity / Gemini config
cp -R skills/omni-search ~/.gemini/config/skills/omni-search

# Claude Code
cp -R skills/omni-search ~/.claude/skills/omni-search
```

---

## Verification

Run the offline test suite and self-test with home env disabled to verify everything works cleanly:

```bash
UNIFIED_SEARCH_DISABLE_HOME_ENV=1 .venv/bin/pytest -v
UNIFIED_SEARCH_DISABLE_HOME_ENV=1 .venv/bin/omni-search --self-test --json
python3 scripts/audit_secrets.py --check-git-history
```

Expected results:
- `pytest` reports `27 passed`.
- `omni-search --self-test --json` outputs `"status": "PASS"` and `"intents_accuracy": "6/6"`.
- `audit_secrets.py` exits `0` with `0` findings.

---

## Troubleshooting

- **Error: all API keys exhausted or unconfigured (`0 key được cấu hình`):**
  1. Run `.venv/bin/omni-search --status` to check whether keys are unconfigured or in cooldown.
  2. Confirm `.env` exists in the working directory or `~/.mcp_env` exists, and that `UNIFIED_SEARCH_DISABLE_HOME_ENV` is not set to `1`.
  3. On macOS GUI apps (Claude Desktop, Antigravity IDE), verify your MCP client launches `.venv/bin/unified-search-mcp` directly or pass keys via `"env"` in the client JSON config.
- **Keys in `.env` are ignored after editing:**
  Check whether the parent shell or MCP client `"env"` block already defines `TAVILY_KEY_POOL`, `EXA_KEY_POOL`, or `LINKUP_KEY_POOL`. Explicit process environment variables always override `.env` and `~/.mcp_env`.
- **Windows JSON config syntax error:**
  Escape backslashes in paths (`C:\\path\\to\\.venv\\Scripts\\unified-search-mcp.exe`) or copy the output printed by `.\scripts\install.ps1`.
- **Legacy state file from an older script version:**
  Delete `${TMPDIR:-/tmp}/unified_search_pool_state.json` and rotate any key that was ever written unhashed in an older state file.

---

## Related

- Reference: [API, CLI, MCP Tools, and Configuration](reference-api-and-cli.md)
- Tutorial: [Getting Started with unified-search-mcp](tutorial-getting-started.md)
- Explanation: [Architecture & Design Decisions](explanation-architecture.md)
- Multi-Client Setup: [Setup & Multi-Client Configuration Guide](SETUP.md)
- Vietnamese Guide: [Hướng Dẫn Nhanh & Bảng Tra Cứu Tiếng Việt](huong-dan-nhanh-vi.md)
