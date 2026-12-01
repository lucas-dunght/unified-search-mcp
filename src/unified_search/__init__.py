"""Unified Search Pool & OmniSearch Engine."""

from __future__ import annotations

__version__ = "2.0.0"

from unified_search.core import (
    execute_web_extract,
    execute_web_search,
    get_pool_status,
)
from unified_search.omni import (
    execute_omni_search,
    omni_search_self_test,
    run_omni_search_sync,
)

__all__ = [
    "__version__",
    "execute_omni_search",
    "execute_web_extract",
    "execute_web_search",
    "get_pool_status",
    "omni_search_self_test",
    "run_omni_search_sync",
]
