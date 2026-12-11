"""
Codeforces Public REST API Fetcher

Fetches public competitive programming stats from Codeforces' official REST API:
    - https://codeforces.com/api/user.info?handles={handle}
    - https://codeforces.com/api/user.status?handle={handle}&from=1&count=1000
"""

import functools
import logging
import requests

logger = logging.getLogger(__name__)

CODEFORCES_API_BASE = "https://codeforces.com/api"


def _empty_codeforces_profile(handle: str, status: str = "unavailable") -> dict:
    return {
        "platform": "codeforces",
        "source": "codeforces_rest_api",
        "handle": handle,
        "rating": 0,
        "max_rating": 0,
        "rank": "unrated",
        "max_rank": "unrated",
        "problems_solved": 0,
        "status": status,
    }


@functools.lru_cache(maxsize=128)
def fetch_codeforces_profile(handle: str) -> dict:
    """
    Fetch public user rating and solved problem count from Codeforces REST API.
    Returns a safe baseline dict on 404s, timeouts, or API errors.
    """
    clean_handle = (handle or "").strip().split("/")[-1]
    if not clean_handle:
        return _empty_codeforces_profile("", status="missing_handle")

    try:
        info_resp = requests.get(
            f"{CODEFORCES_API_BASE}/user.info",
            params={"handles": clean_handle},
            timeout=6,
        )
        if info_resp.status_code != 200:
            return _empty_codeforces_profile(clean_handle)

        info_json = info_resp.json()
        if info_json.get("status") != "OK" or not info_json.get("result"):
            return _empty_codeforces_profile(clean_handle, status="not_found")

        user = info_json["result"][0]
        solved_problems = set()

        try:
            status_resp = requests.get(
                f"{CODEFORCES_API_BASE}/user.status",
                params={"handle": clean_handle, "from": 1, "count": 1000},
                timeout=6,
            )
            if status_resp.status_code == 200:
                status_json = status_resp.json()
                if status_json.get("status") == "OK":
                    for sub in status_json.get("result", []):
                        if sub.get("verdict") == "OK":
                            prob = sub.get("problem", {})
                            prob_key = f"{prob.get('contestId', '')}-{prob.get('index', '')}-{prob.get('name', '')}"
                            solved_problems.add(prob_key)
        except requests.RequestException as exc:
            logger.debug("Codeforces submission history fetch failed for %s: %s", clean_handle, exc)

        return {
            "platform": "codeforces",
            "source": "codeforces_rest_api",
            "handle": user.get("handle", clean_handle),
            "rating": int(user.get("rating") or 0),
            "max_rating": int(user.get("maxRating") or 0),
            "rank": user.get("rank") or "unrated",
            "max_rank": user.get("maxRank") or "unrated",
            "problems_solved": len(solved_problems),
            "status": "ok",
        }
    except (requests.RequestException, ValueError, KeyError) as exc:
        logger.warning("Codeforces API error for '%s': %s", clean_handle, exc)
        return _empty_codeforces_profile(clean_handle)
