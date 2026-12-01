# ==============================================================================
# Unified Search MCP - Cross-Platform Installer & Config Generator (Windows)
# ==============================================================================

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir

Write-Host "🚀 [Unified Search MCP] Setting up environment in: $RootDir" -ForegroundColor Cyan

$VenvDir = Join-Path $RootDir ".venv"
$PythonExe = Join-Path $VenvDir "Scripts\python.exe"
$McpBin = Join-Path $VenvDir "Scripts\unified-search-mcp.exe"

if (-not (Test-Path $VenvDir)) {
    Write-Host "📦 Creating virtualenv at $VenvDir..." -ForegroundColor Yellow
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv $VenvDir --python 3.12
        uv pip install --python $PythonExe -e $RootDir
    } else {
        python -m venv $VenvDir
        & $PythonExe -m pip install --upgrade pip
        & $PythonExe -m pip install -e $RootDir
    }
} else {
    Write-Host "✅ Virtualenv already exists. Refreshing editable install..." -ForegroundColor Green
    & $PythonExe -m pip install -e $RootDir
}

$LocalEnv = Join-Path $RootDir ".env"
$ExampleEnv = Join-Path $RootDir ".env.example"
if ((-not (Test-Path $LocalEnv)) -and (Test-Path $ExampleEnv)) {
    Write-Host "📝 Creating gitignored $LocalEnv from .env.example..." -ForegroundColor Yellow
    Copy-Item $ExampleEnv $LocalEnv
    Write-Host "   -> Remember to replace placeholder keys in $LocalEnv with your real API keys."
}

$JsonMcpBin = $McpBin.Replace("\", "\\")

Write-Host ""
Write-Host "==============================================================================" -ForegroundColor Green
Write-Host "🎉 INSTALLATION COMPLETE! USE THESE CONFIG SNIPPETS FOR YOUR MCP CLIENTS:" -ForegroundColor Green
Write-Host "==============================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "1. JSON Config (Claude Desktop, Cursor, Antigravity, Gemini CLI):" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------------------------"
Write-Host @"
{
  "mcpServers": {
    "unified-search": {
      "command": "$JsonMcpBin",
      "args": []
    }
  }
}
"@

Write-Host ""
Write-Host "2. Claude Code CLI:" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------------------------"
Write-Host "claude mcp add unified-search `"$McpBin`""
Write-Host ""
Write-Host "==============================================================================" -ForegroundColor Green
