"""Environment file loader with hot-reload and secret scrubbing."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Dict, Iterable, List

logger = logging.getLogger("unified-search")

_file_mtimes: Dict[Path, float] = {}
_loaded_from_files: Dict[str, str] = {}

_TAVILY_KEY_PATTERN = re.compile(r"tvly-[A-Za-z0-9_-]{12,}")


def reset_env_cache() -> None:
    """Reset tracked file mtimes and file-loaded env state (primarily for tests)."""
    _file_mtimes.clear()
    _loaded_from_files.clear()


def _parse_env_lines(content: str) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if (len(val) >= 2) and (
            (val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")
        ):
            val = val[1:-1]
        if key:
            parsed[key] = val
    return parsed


def _candidate_env_files() -> List[Path]:
    """Return env files ordered from lowest to highest precedence."""
    files: List[Path] = []
    if os.environ.get("UNIFIED_SEARCH_DISABLE_HOME_ENV") != "1":
        files.append(Path.home() / ".mcp_env")
    files.append(Path.cwd() / ".env")
    custom_env = os.environ.get("UNIFIED_SEARCH_ENV_FILE", "").strip()
    if custom_env:
        files.append(Path(custom_env).expanduser())
    return files


def load_env_files(force: bool = False) -> None:
    """Load env files with hot-reload while preserving explicit process env vars.

    Precedence (highest to lowest):
      1. Explicit process environment variables
      2. UNIFIED_SEARCH_ENV_FILE
      3. ./.env (current working directory)
      4. ~/.mcp_env (unless UNIFIED_SEARCH_DISABLE_HOME_ENV=1)
    """
    candidates = [p for p in _candidate_env_files() if p.is_file()]
    if not candidates:
        return

    needs_reload = force
    current_mtimes: Dict[Path, float] = {}
    for path in candidates:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        current_mtimes[path] = mtime
        if _file_mtimes.get(path) != mtime:
            needs_reload = True

    if not needs_reload and set(_file_mtimes.keys()) == set(current_mtimes.keys()):
        return

    _file_mtimes.clear()
    _file_mtimes.update(current_mtimes)

    # Clear previously file-loaded keys that were not externally modified
    for k, prev_val in list(_loaded_from_files.items()):
        if os.environ.get(k) == prev_val:
            os.environ.pop(k, None)
        _loaded_from_files.pop(k, None)

    for path in candidates:
        try:
            content = path.read_text(encoding="utf-8")
            entries = _parse_env_lines(content)
        except Exception as exc:
            logger.warning("Cannot read env file %s: %s", path, exc)
            continue

        for key, val in entries.items():
            # Never overwrite an externally-set process env variable
            if key in os.environ and key not in _loaded_from_files:
                continue
            os.environ[key] = val
            _loaded_from_files[key] = val


def scrub_secrets(text: str, secrets: Iterable[str] = ()) -> str:
    """Redact known secrets and Tavily key patterns from logs or error output."""
    if not text:
        return text
    cleaned = text
    for secret in secrets:
        if secret and len(secret) >= 8:
            cleaned = cleaned.replace(secret, "***REDACTED***")
    cleaned = _TAVILY_KEY_PATTERN.sub("tvly-***REDACTED***", cleaned)
    return cleaned
