"""CLI entry point for OmniSearch and pool diagnostics."""

from __future__ import annotations

import argparse
import json
import sys

from unified_search.core import get_pool_status
from unified_search.omni import omni_search_self_test, run_omni_search_sync


def main() -> int:
    parser = argparse.ArgumentParser(description="OmniSearch CLI Tool")
    parser.add_argument("--query", "-q", type=str, default="", help="Query or URL to search/extract")
    parser.add_argument(
        "--profile",
        "-p",
        choices=["quick", "balanced", "deep"],
        default="balanced",
        help="Search execution profile",
    )
    parser.add_argument("--intent", "-i", type=str, default=None, help="Explicit intent override")
    parser.add_argument(
        "--provider",
        choices=["auto", "tavily", "exa", "linkup"],
        default="auto",
        help="Explicit search provider override",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "news", "legal", "academic", "code", "company", "deep", "hybrid"],
        default=None,
        help="Explicit search mode override",
    )
    parser.add_argument("--status", action="store_true", help="Print key pool and routing status")
    parser.add_argument("--dry-run", action="store_true", help="Dry run intent classification and config")
    parser.add_argument("--self-test", action="store_true", help="Run deterministic self-test")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format")

    args = parser.parse_args()

    if args.self_test:
        res = omni_search_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("status") == "PASS" else 1

    if args.status:
        status_md = get_pool_status()
        if args.json:
            print(json.dumps({"status": "OK", "report": status_md}, ensure_ascii=False, indent=2))
        else:
            print(status_md)
        return 0

    if not args.query:
        print(
            json.dumps(
                {
                    "status": "ERROR",
                    "error": "MISSING_QUERY",
                    "message": "Provide a query via --query '...', or run --status / --self-test",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    res = run_omni_search_sync(
        query=args.query,
        profile=args.profile,
        intent=args.intent,
        dry_run=args.dry_run,
        provider=args.provider,
        mode=args.mode,
    )

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"\n🔍 [OmniSearch] Results ({res.get('profile')}, intent={res.get('intent')}, mode={res.get('mode')}):")
        print(f"Sources: {res.get('results_count')} ({res.get('elapsed_ms')}ms)\n")
        if res.get("raw_markdown"):
            print(res.get("raw_markdown"))
        elif res.get("evidence"):
            for e in res.get("evidence", []):
                print(f"- [{e.get('title')}]({e.get('url')}) - {e.get('snippet', '')[:100]}...")

    return 0 if res.get("status") in ("PASS", "DRY_RUN_OK") else 1


if __name__ == "__main__":
    sys.exit(main())
