#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Unified Search MCP - Cross-Platform Installer & Config Generator (macOS/Linux)
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "🚀 [Unified Search MCP] Setting up environment in: ${ROOT_DIR}"

# 1. Create virtualenv and install package in editable mode
if [ ! -d "${ROOT_DIR}/.venv" ]; then
    echo "📦 Creating virtualenv at ${ROOT_DIR}/.venv..."
    if command -v uv &> /dev/null; then
        uv venv "${ROOT_DIR}/.venv" --python 3.12 || uv venv "${ROOT_DIR}/.venv"
        uv pip install --python "${ROOT_DIR}/.venv/bin/python" -e "${ROOT_DIR}"
    else
        python3 -m venv "${ROOT_DIR}/.venv"
        "${ROOT_DIR}/.venv/bin/pip" install --upgrade pip
        "${ROOT_DIR}/.venv/bin/pip" install -e "${ROOT_DIR}"
    fi
else
    echo "✅ Virtualenv already exists. Refreshing editable install..."
    if command -v uv &> /dev/null; then
        uv pip install --python "${ROOT_DIR}/.venv/bin/python" -e "${ROOT_DIR}"
    else
        "${ROOT_DIR}/.venv/bin/pip" install -e "${ROOT_DIR}"
    fi
fi

# 2. Create local .env from .env.example if neither .env nor ~/.mcp_env exists
if [ ! -f "${ROOT_DIR}/.env" ] && [ -f "${ROOT_DIR}/.env.example" ]; then
    echo "📝 Creating gitignored ${ROOT_DIR}/.env from .env.example..."
    cp "${ROOT_DIR}/.env.example" "${ROOT_DIR}/.env"
    chmod 600 "${ROOT_DIR}/.env"
    echo "   -> Remember to replace placeholder keys in ${ROOT_DIR}/.env with your real API keys."
fi

MCP_BIN="${ROOT_DIR}/.venv/bin/unified-search-mcp"
CLI_BIN="${ROOT_DIR}/.venv/bin/omni-search"

echo ""
echo "=============================================================================="
echo "🎉 INSTALLATION COMPLETE! USE THESE CONFIG SNIPPETS FOR YOUR MCP CLIENTS:"
echo "=============================================================================="
echo ""
echo "CLI binary: ${CLI_BIN}"
echo "MCP server: ${MCP_BIN}"
echo ""
echo "1. JSON Config (Claude Desktop, Cursor, Antigravity, Gemini CLI):"
echo "------------------------------------------------------------------------------"
cat << EOF
{
  "mcpServers": {
    "unified-search": {
      "command": "${MCP_BIN}",
      "args": []
    }
  }
}
EOF

echo ""
echo "2. Claude Code CLI:"
echo "------------------------------------------------------------------------------"
echo "claude mcp add unified-search \"${MCP_BIN}\""

echo ""
echo "3. OpenAI Codex CLI (~/.codex/config.toml):"
echo "------------------------------------------------------------------------------"
cat << EOF
[mcp_servers.unified-search]
  command = "${MCP_BIN}"
  args = []
  enabled = true
  startup_timeout_sec = 15
  tool_timeout_sec = 120
EOF
echo ""
echo "=============================================================================="
