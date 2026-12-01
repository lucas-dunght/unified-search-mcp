"""Key pool manager, SHA-256 cooldown persistence, TTL cache, and shared HTTP client."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx

from unified_search.env import load_env_files, scrub_secrets

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("unified-search")

COOLDOWN_QUOTA_SECONDS = 3600    # 401, 402, 403, 432, 433
COOLDOWN_RATELIMIT_SECONDS = 60  # 429
COOLDOWN_TRANSIENT_SECONDS = 30  # 5xx / timeout
CACHE_TTL_SECONDS = 300          # 5-minute in-memory TTL cache


def get_state_file() -> Path:
    """Return the shared state file path (overridable via UNIFIED_SEARCH_STATE_FILE)."""
    custom = os.environ.get("UNIFIED_SEARCH_STATE_FILE", "").strip()
    if custom:
        return Path(custom).expanduser()
    return Path(tempfile.gettempdir()) / "unified_search_pool_state.json"


def key_id(key: str) -> str:
    """One-way state identifier for an API key; never writes raw keys to disk."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


class KeyPoolManager:
    """Manage multi-provider key pools, round-robin cursors, and tiered cooldowns."""

    def __init__(self, state_file: Optional[Path] = None):
        self._explicit_state_file = state_file
        # {key_id(key): {"expire_at": float, "reason": str, "status": int}}
        self.cooldowns: Dict[str, dict] = {}
        self.rr_cursor: Dict[str, int] = {"tavily": 0, "exa": 0, "linkup": 0}
        # {"provider:masked_key": {"ok": int, "err": int}}
        self.stats: Dict[str, Dict[str, int]] = {}
        self._load_state()

    @property
    def state_file(self) -> Path:
        return self._explicit_state_file or get_state_file()

    def _load_state(self) -> None:
        sf = self.state_file
        if not sf.exists():
            return
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            now = time.time()
            raw_cd = data.get("cooldowns", {})
            # Keep only active cooldowns keyed by valid 16-hex SHA-256 key_id
            self.cooldowns = {
                k: v
                for k, v in raw_cd.items()
                if isinstance(v, dict)
                and v.get("expire_at", 0) > now
                and re.fullmatch(r"[0-9a-f]{16}", k)
            }
            for p in ("tavily", "exa", "linkup"):
                if p in data.get("rr_cursor", {}):
                    self.rr_cursor[p] = int(data["rr_cursor"][p])
            self.stats = data.get("stats", {})
        except Exception:
            pass

    def _save_state(self) -> None:
        sf = self.state_file
        try:
            sf.parent.mkdir(parents=True, exist_ok=True)
            now = time.time()
            active_cd = {
                k: v
                for k, v in self.cooldowns.items()
                if isinstance(v, dict)
                and v.get("expire_at", 0) > now
                and re.fullmatch(r"[0-9a-f]{16}", k)
            }
            payload = {
                "cooldowns": active_cd,
                "rr_cursor": self.rr_cursor,
                "stats": self.stats,
                "updated_at": now,
            }
            sf.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            try:
                os.chmod(sf, 0o600)
            except Exception:
                pass
        except Exception:
            pass

    def parse_pool(self, env_pool_var: str, single_var: str) -> List[str]:
        """Parse comma-separated keys from pool env var or fall back to single key var."""
        load_env_files()
        raw_pool = os.environ.get(env_pool_var, "").strip()
        keys: List[str] = []
        if raw_pool:
            for k in raw_pool.split(","):
                k = k.strip()
                if k and k not in keys:
                    keys.append(k)
        if not keys:
            single = os.environ.get(single_var, "").strip()
            if single:
                keys.append(single)
        return keys

    def get_keys(self, provider: str) -> List[str]:
        provider = provider.lower()
        if provider == "tavily":
            return self.parse_pool("TAVILY_KEY_POOL", "TAVILY_API_KEY")
        if provider == "exa":
            return self.parse_pool("EXA_KEY_POOL", "EXA_API_KEY")
        if provider == "linkup":
            return self.parse_pool("LINKUP_KEY_POOL", "LINKUP_API_KEY")
        return []

    def get_all_configured_keys(self) -> List[str]:
        """Return all configured keys across providers (used for secret scrubbing)."""
        all_keys: List[str] = []
        for p in ("tavily", "exa", "linkup"):
            all_keys.extend(self.get_keys(p))
        return all_keys

    def get_ordered_keys(self, provider: str) -> List[Tuple[int, str]]:
        """Return [(1-based_index, key)] ordered by round-robin cursor."""
        self._load_state()
        provider = provider.lower()
        keys = self.get_keys(provider)
        n = len(keys)
        if n == 0:
            return []
        start_idx = self.rr_cursor.get(provider, 0) % n
        self.rr_cursor[provider] = (start_idx + 1) % n
        self._save_state()

        ordered: List[Tuple[int, str]] = []
        for offset in range(n):
            actual_idx = (start_idx + offset) % n
            ordered.append((actual_idx + 1, keys[actual_idx]))
        return ordered

    def is_cooled_down(self, key: str) -> bool:
        kid = key_id(key)
        info = self.cooldowns.get(kid)
        if not info:
            return False
        if time.time() < info.get("expire_at", 0):
            return True
        del self.cooldowns[kid]
        self._save_state()
        return False

    def record_success(self, provider: str, key: str) -> None:
        masked = f"{provider.lower()}:{self.mask_key(key)}"
        entry = self.stats.setdefault(masked, {"ok": 0, "err": 0})
        entry["ok"] = entry.get("ok", 0) + 1
        kid = key_id(key)
        if kid in self.cooldowns:
            del self.cooldowns[kid]
        self._save_state()

    def mark_failure(self, provider: str, key: str, status_code: int, error_msg: str) -> None:
        masked_key = self.mask_key(key)
        stat_key = f"{provider.lower()}:{masked_key}"
        entry = self.stats.setdefault(stat_key, {"ok": 0, "err": 0})
        entry["err"] = entry.get("err", 0) + 1

        if status_code in (401, 402, 403, 432, 433):
            cd_sec = COOLDOWN_QUOTA_SECONDS
            reason = f"Quota/Auth (HTTP {status_code})"
        elif status_code == 429:
            cd_sec = COOLDOWN_RATELIMIT_SECONDS
            reason = "Rate Limit (HTTP 429)"
        else:
            cd_sec = COOLDOWN_TRANSIENT_SECONDS
            reason = f"Transient/Server (HTTP {status_code})"

        self.cooldowns[key_id(key)] = {
            "expire_at": time.time() + cd_sec,
            "reason": reason,
            "status": status_code,
        }
        self._save_state()

        safe_msg = scrub_secrets(error_msg, [key])
        logger.warning(
            "[%s] Key %s error %s: %s -> Cooldown %ds.",
            provider,
            masked_key,
            reason,
            safe_msg[:120],
            cd_sec,
        )

    @staticmethod
    def mask_key(key: str) -> str:
        if len(key) <= 8:
            return "***"
        return f"{key[:4]}...{key[-4:]}"


class TTLCache:
    """Simple bounded in-memory TTL cache."""

    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS, max_entries: int = 128):
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self.store: Dict[str, Tuple[float, str]] = {}

    def get(self, cache_key: str) -> Optional[str]:
        item = self.store.get(cache_key)
        if not item:
            return None
        expire_at, val = item
        if time.time() < expire_at:
            return val
        del self.store[cache_key]
        return None

    def set(self, cache_key: str, val: str) -> None:
        if len(self.store) >= self.max_entries:
            oldest_k = min(self.store.keys(), key=lambda k: self.store[k][0])
            del self.store[oldest_k]
        self.store[cache_key] = (time.time() + self.ttl, val)


pool_mgr = KeyPoolManager()
search_cache = TTLCache()

_shared_client: Optional[httpx.AsyncClient] = None


def get_http_client() -> httpx.AsyncClient:
    global _shared_client
    if _shared_client is None or _shared_client.is_closed:
        _shared_client = httpx.AsyncClient(
            timeout=httpx.Timeout(25.0, connect=8.0),
            limits=httpx.Limits(max_keepalive_connections=15, max_connections=30),
            follow_redirects=True,
        )
    return _shared_client


async def close_http_client() -> None:
    global _shared_client
    if _shared_client is not None and not _shared_client.is_closed:
        await _shared_client.aclose()
        _shared_client = None
