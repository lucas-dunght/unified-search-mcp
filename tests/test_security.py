"""Security & hygiene regression tests: zero raw-key persistence, scrubbing, env precedence."""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import stat
from pathlib import Path

import pytest

from unified_search.env import load_env_files, reset_env_cache, scrub_secrets
from unified_search.pool import KeyPoolManager, key_id


def test_cooldown_never_writes_raw_key_to_disk(tmp_path: Path):
    state_file = tmp_path / "state.json"
    mgr = KeyPoolManager(state_file=state_file)
    fake_key = "tvly-FAKE-TEST-ABCDEFGH123456"

    assert not mgr.is_cooled_down(fake_key)
    mgr.mark_failure("tavily", fake_key, 429, f"Rate limit hit for {fake_key}")

    assert mgr.is_cooled_down(fake_key)
    raw_text = state_file.read_text(encoding="utf-8")
    assert fake_key not in raw_text
    assert key_id(fake_key) in raw_text

    if os.name == "posix":
        mode = stat.S_IMODE(state_file.stat().st_mode)
        assert mode == 0o600

    mgr.record_success("tavily", fake_key)
    assert not mgr.is_cooled_down(fake_key)


def test_legacy_raw_key_cooldown_is_purged_on_load(tmp_path: Path):
    state_file = tmp_path / "state.json"
    fake_key = "tvly-FAKE-TEST-LEGACY999999"
    valid_hash = key_id("exa-FAKE-TEST-VALID111111")

    legacy_payload = {
        "cooldowns": {
            fake_key: {"expire_at": 9999999999.0, "reason": "legacy", "status": 429},
            valid_hash: {"expire_at": 9999999999.0, "reason": "hashed", "status": 429},
        },
        "rr_cursor": {"tavily": 1, "exa": 0, "linkup": 0},
        "stats": {},
    }
    state_file.write_text(json.dumps(legacy_payload), encoding="utf-8")

    mgr = KeyPoolManager(state_file=state_file)
    assert fake_key not in mgr.cooldowns
    assert valid_hash in mgr.cooldowns

    mgr._save_state()
    assert fake_key not in state_file.read_text(encoding="utf-8")


def test_scrub_secrets_redacts_keys_in_logs_and_errors(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    state_file = tmp_path / "state.json"
    mgr = KeyPoolManager(state_file=state_file)
    secret_key = "exa-FAKE-TEST-SECRET-XYZ-987654"
    tvly_key = "tvly-FAKE-TEST-SECRET-ABC-123456"

    with caplog.at_level(logging.WARNING, logger="unified-search"):
        mgr.mark_failure("exa", secret_key, 401, f"Unauthorized key={secret_key} fallback={tvly_key}")

    assert secret_key not in caplog.text
    assert tvly_key not in caplog.text
    assert "***REDACTED***" in caplog.text

    scrubbed = scrub_secrets(f"Error using {secret_key} and {tvly_key}", [secret_key, tvly_key])
    assert secret_key not in scrubbed
    assert tvly_key not in scrubbed


def test_env_precedence_process_gt_custom_gt_cwd_gt_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    (fake_home / ".mcp_env").write_text('export TAVILY_KEY_POOL="home-key"\n', encoding="utf-8")

    cwd_dir = tmp_path / "work"
    cwd_dir.mkdir()
    (cwd_dir / ".env").write_text(
        'TAVILY_KEY_POOL="cwd-key"\nEXA_KEY_POOL="cwd-exa"\n', encoding="utf-8"
    )

    custom_env = tmp_path / "custom.env"
    custom_env.write_text('EXA_KEY_POOL="custom-exa"\nLINKUP_KEY_POOL="custom-linkup"\n', encoding="utf-8")

    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.chdir(cwd_dir)
    monkeypatch.setenv("UNIFIED_SEARCH_DISABLE_HOME_ENV", "0")
    monkeypatch.setenv("UNIFIED_SEARCH_ENV_FILE", str(custom_env))
    monkeypatch.setenv("LINKUP_KEY_POOL", "process-linkup")

    reset_env_cache()
    load_env_files(force=True)

    assert os.environ["TAVILY_KEY_POOL"] == "cwd-key"       # ./.env overrides ~/.mcp_env
    assert os.environ["EXA_KEY_POOL"] == "custom-exa"       # UNIFIED_SEARCH_ENV_FILE overrides ./.env
    assert os.environ["LINKUP_KEY_POOL"] == "process-linkup"  # process env overrides all files


def test_audit_secrets_catches_synthetic_leak_and_personal_path():
    audit_path = Path(__file__).resolve().parent.parent / "scripts" / "audit_secrets.py"
    spec = importlib.util.spec_from_file_location("audit_secrets", audit_path)
    assert spec and spec.loader
    audit_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit_mod)

    synthetic_token = "tvly" + "-SyntheticAuditCheck123456"
    synthetic_path = "/Users/" + "alice_dev/workspace"

    findings_key = audit_mod.scan_text("src/demo.py", f'API = "{synthetic_token}"\n')
    assert len(findings_key) == 1
    assert "Tavily API Key" in findings_key[0]

    findings_path = audit_mod.scan_text("README.md", f"Path is {synthetic_path}\n")
    assert len(findings_path) == 1
    assert "personal macOS path" in findings_path[0]

    findings_forbidden = audit_mod.scan_text(".env", "TAVILY_KEY_POOL=placeholder\n")
    assert any("forbidden tracked file" in f for f in findings_forbidden)
