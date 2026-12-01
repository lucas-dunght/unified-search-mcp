# Security Policy & Key Hygiene

## 1. Zero Hardcoded Secrets & Environment Precedence

`unified-search-mcp` never stores API keys in source code or repository configuration. Keys are loaded dynamically at runtime with the following precedence (highest to lowest):

1. Explicit process environment variables passed by your shell, container, or MCP client.
2. Custom file pointed to by `UNIFIED_SEARCH_ENV_FILE`.
3. Project-local `.env` file in the working directory (gitignored).
4. User home file `~/.mcp_env` (can be disabled with `UNIFIED_SEARCH_DISABLE_HOME_ENV=1`).

## 2. Zero Raw-Key Disk Persistence (`key_id` SHA-256 Hashing)

To synchronize round-robin cursors and cooldown timers across concurrent agent processes, `KeyPoolManager` writes state to `$TMPDIR/unified_search_pool_state.json` (or `UNIFIED_SEARCH_STATE_FILE`) with `0600` (`rw-------`) POSIX permissions:

- **Cooldown map keys:** Every key is hashed with one-way `SHA-256` truncated to 16 hex characters (`key_id(key) = sha256(key)[:16]`). Raw API keys are **never** written to disk.
- **State file sanitization on load & save:** Both `_load_state()` and `_save_state()` enforce `[0-9a-f]{16}` on cooldown keys, automatically purging any legacy non-hashed entries.
- **Usage statistics:** Recorded strictly under masked identifiers such as `tavily:tvly...abcd`.

## 3. Log & Error Message Scrubbing

Upstream HTTP error bodies and exception messages are passed through `scrub_secrets()` before being written to `stderr` logs or returned in tool/CLI error summaries, preventing accidental echo of credentials by third-party endpoints.

## 4. Secret Scanning & Pre-Commit Protection

- Run `python3 scripts/audit_secrets.py` (working tree) or `python3 scripts/audit_secrets.py --check-git-history` (full commit history) before pushing.
- CI automatically enforces both `audit_secrets.py --check-git-history` and `gitleaks` on every push and pull request.

## 5. Key Rotation Checklist

If you suspect a key was ever exposed on disk (for example in an older state file or shell history):

1. Revoke and regenerate the key in the provider dashboard (Tavily / Exa / Linkup).
2. Remove the temporary state file (`rm -f "${TMPDIR:-/tmp}/unified_search_pool_state.json"`).
3. Update your `.env` or `~/.mcp_env` with the new key (hot-reloaded automatically).
