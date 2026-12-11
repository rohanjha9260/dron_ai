"""
CLIST.by Unified Competitive Programming API Fetcher

Provides a unified integration for platforms tracked via CLIST (https://clist.by/api/v4/):
    - CodeChef (codechef.com)
    - GeeksforGeeks (geeksforgeeks.org)
    - AtCoder (atcoder.jp)
    - HackerRank (hackerrank.com)
    - Kaggle (kaggle.com)

Requires optional CLIST_USERNAME and CLIST_API_KEY environment variables.
Falls back cleanly without crashing when credentials are absent or the API is unreachable.
"""

import functools
import logging
import os
import requests

logger = logging.getLogger(__name__)

CLIST_API_URL = "https://clist.by/api/v4/account/"

CLIST_RESOURCE_MAP = {
    "codechef": "codechef.com",
    "geeksforgeeks": "geeksforgeeks.org",
    "gfg": "geeksforgeeks.org",
    "atcoder": "atcoder.jp",
    "hackerrank": "hackerrank.com",
    "kaggle": "kaggle.com",
}


def _extract_handle(raw: str) -> str:
    value = (raw or "").strip().rstrip("/")
    if not value:
        return ""
    return value.split("/")[-1]


def _empty_clist_account(platform: str, handle: str, status: str = "unavailable") -> dict:
    return {
        "platform": platform,
        "source": "clist_unified_api",
        "handle": handle,
        "rating": 0,
        "max_rating": 0,
        "n_contests": 0,
        "status": status,
    }


@functools.lru_cache(maxsize=256)
def fetch_clist_account(platform: str, raw_handle: str) -> dict:
    """
    Query CLIST.by v4 unified account endpoint for a given platform and handle.
    """
    norm_platform = (platform or "").strip().lower()
    resource = CLIST_RESOURCE_MAP.get(norm_platform)
    handle = _extract_handle(raw_handle)

    if not resource or not handle:
        return _empty_clist_account(norm_platform, handle, status="missing_handle")

    clist_user = os.getenv("CLIST_USERNAME", "").strip()
    clist_key = os.getenv("CLIST_API_KEY", "").strip()
    if not clist_user or not clist_key:
        return _empty_clist_account(norm_platform, handle, status="clist_credentials_not_configured")

    try:
        resp = requests.get(
            CLIST_API_URL,
            params={"resource": resource, "handle": handle, "limit": 1},
            headers={"Authorization": f"ApiKey {clist_user}:{clist_key}"},
            timeout=6,
        )
        if resp.status_code != 200:
            return _empty_clist_account(norm_platform, handle, status=f"http_{resp.status_code}")

        payload = resp.json()
        objects = payload.get("objects") or []
        if not objects:
            return _empty_clist_account(norm_platform, handle, status="not_found")

        acct = objects[0]
        return {
            "platform": norm_platform,
            "source": "clist_unified_api",
            "handle": acct.get("handle", handle),
            "rating": int(acct.get("rating") or 0),
            "max_rating": int((acct.get("info") or {}).get("max_rating") or acct.get("rating") or 0),
            "n_contests": int(acct.get("n_contests") or 0),
            "status": "ok",
        }
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logger.warning("CLIST API error for %s/%s: %s", norm_platform, handle, exc)
        return _empty_clist_account(norm_platform, handle, status="unavailable")
