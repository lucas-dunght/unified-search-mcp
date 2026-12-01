#!/usr/bin/env python3
"""Zero-dependency secret & personal-data auditor for working tree, staged files, and git history."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_FILENAMES = (
    re.compile(r"(^|/)\.env$"),
    re.compile(r"(^|/)\.env\.(?!example$)"),
    re.compile(r"(^|/)\.mcp_env$"),
    re.compile(r"search_pool_state.*\.json$"),
)

# Construct sensitive regexes dynamically so this script does not self-match literal tokens.
SECRET_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("Tavily API Key", re.compile("tvly" + r"-[A-Za-z0-9_-]{12,}")),
    ("OpenAI-style Secret Key", re.compile("sk" + r"-[A-Za-z0-9_-]{20,}")),
    ("GitHub Personal Access Token", re.compile("gh[po]" + r"_[A-Za-z0-9]{20,}")),
    ("Google API Key", re.compile("AIza" + r"[0-9A-Za-z_-]{35}")),
    ("AWS Access Key ID", re.compile("AKIA" + r"[0-9A-Z]{16}")),
    (
        "Non-placeholder UUID API Key Assignment",
        re.compile(
            r"(?:EXA|LINKUP|TAVILY)_(?:KEY_POOL|API_KEY)\s*=\s*['\"]?"
            r"(?![0]{8}-)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            re.IGNORECASE,
        ),
    ),
]

PERSONAL_PATH_PATTERN = re.compile(r"/Users/[A-Za-z0-9_.-]+")
ALLOWED_MAC_USERS = {
    "youruser",
    "username",
    "user",
    "example",
    "runner",
    "actions",
    "<user>",
}

ALLOWLIST_LINE_MARKERS = (
    "your-key",
    "FAKE-TEST",
    "placeholder",
    "tvly-key",
    "***REDACTED***",
    "00000000-0000-0000-0000-000000000000",
    "tvly-...",
)


def _run_git(args: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _is_git_repo() -> bool:
    return (REPO_ROOT / ".git").exists() and _run_git(["rev-parse", "--is-inside-work-tree"]).returncode == 0


def _line_is_allowlisted(line: str) -> bool:
    return any(marker in line for marker in ALLOWLIST_LINE_MARKERS)


def scan_text(label: str, text: str) -> List[str]:
    findings: List[str] = []
    for pat in FORBIDDEN_FILENAMES:
        if pat.search(label):
            findings.append(f"{label}: forbidden tracked file matching {pat.pattern}")
            break

    for lineno, line in enumerate(text.splitlines(), 1):
        if _line_is_allowlisted(line):
            continue
        for rule_name, regex in SECRET_PATTERNS:
            if regex.search(line):
                findings.append(f"{label}:{lineno}: potential {rule_name} detected")
        for m in PERSONAL_PATH_PATTERN.finditer(line):
            username = m.group(0).split("/Users/", 1)[1]
            if username.lower() not in ALLOWED_MAC_USERS:
                findings.append(f"{label}:{lineno}: personal macOS path '{m.group(0)}' detected")
    return findings


def _iter_working_tree_files() -> Iterable[Tuple[str, str]]:
    if _is_git_repo():
        res = _run_git(["ls-files", "-z"])
        if res.returncode == 0:
            for rel in res.stdout.split("\0"):
                if not rel:
                    continue
                p = REPO_ROOT / rel
                if p.is_file():
                    try:
                        yield rel, p.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
            return

    skip_dirs = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "build"}
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in skip_dirs and not d.endswith(".egg-info")]
        for fn in sorted(files):
            p = Path(root) / fn
            rel = p.relative_to(REPO_ROOT).as_posix()
            if rel == ".env" or rel.startswith(".env.") and rel != ".env.example":
                continue
            try:
                yield rel, p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue


def _iter_staged_files() -> Iterable[Tuple[str, str]]:
    res = _run_git(["diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"])
    if res.returncode != 0:
        raise RuntimeError(f"git diff --cached failed: {res.stderr.strip()}")
    for rel in res.stdout.split("\0"):
        if not rel:
            continue
        blob = _run_git(["show", f":{rel}"])
        if blob.returncode == 0:
            yield rel, blob.stdout


def _scan_git_history() -> List[str]:
    if not _is_git_repo():
        return ["Not inside a Git repository; cannot scan history."]
    findings: List[str] = []

    commits = _run_git(["rev-list", "--all"])
    if commits.returncode != 0:
        return [f"git rev-list failed: {commits.stderr.strip()}"]

    for sha in commits.stdout.splitlines():
        if not sha:
            continue
        msg = _run_git(["show", "-s", "--format=%B", sha])
        findings.extend(scan_text(f"commit:{sha[:8]}:message", msg.stdout))

    objs = _run_git(["rev-list", "--objects", "--all"])
    for line in objs.stdout.splitlines():
        parts = line.split(" ", 1)
        if len(parts) != 2:
            continue
        oid, path = parts
        kind = _run_git(["cat-file", "-t", oid])
        if kind.stdout.strip() != "blob":
            continue
        blob = subprocess.run(
            ["git", "cat-file", "-p", oid],
            cwd=REPO_ROOT,
            capture_output=True,
            check=False,
        )
        content = blob.stdout.decode("utf-8", errors="ignore")
        findings.extend(scan_text(f"history:{path}@{oid[:8]}", content))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit repository for secrets and personal paths.")
    parser.add_argument("--staged", action="store_true", help="Scan staged Git changes only")
    parser.add_argument(
        "--check-git-history",
        action="store_true",
        help="Scan all commits and blobs in Git history",
    )
    args = parser.parse_args()

    findings: List[str] = []
    if args.check_git_history:
        findings = _scan_git_history()
    elif args.staged:
        for label, text in _iter_staged_files():
            findings.extend(scan_text(label, text))
    else:
        for label, text in _iter_working_tree_files():
            findings.extend(scan_text(label, text))

    if findings:
        print(f"FAIL: {len(findings)} security/privacy finding(s):", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    scope = "git history" if args.check_git_history else ("staged files" if args.staged else "working tree")
    print(f"OK: 0 secret or personal-path findings in {scope}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
