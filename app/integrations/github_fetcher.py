"""
GitHub REST API Fetcher

Fetches public profile data from GitHub REST API:
    - Total repositories
    - Total commits (across public repos)
    - Programming language distribution
    - Contribution frequency

API Endpoint: https://api.github.com/users/{username}/repos
Headers: Accept: application/vnd.github+json

Rate Limits:
    - Unauthenticated: 60 requests/hour
    - Authenticated (with PAT): 5,000 requests/hour
"""

import os
import requests
import logging
import functools

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
GITHUB_ACCEPT_HEADER = "application/vnd.github+json"


def _get_headers() -> dict:
    """Build GitHub API request headers with optional authentication."""
    headers = {
        "Accept": GITHUB_ACCEPT_HEADER,
    }
    pat = os.getenv("GITHUB_PAT")
    if pat:
        headers["Authorization"] = f"Bearer {pat}"
    return headers


@functools.lru_cache(maxsize=128)
def _fetch_github_stats_cached(username: str) -> dict:
    """Internal cached helper for fetching GitHub stats. Raises on rate-limit/network errors."""
    logger.info(f"Fetching GitHub stats for: {username}")

    result = {
        "total_repos": 0,
        "total_commits": 0,
        "languages": [],
        "top_language": None,
    }

    if not username:
        return result

    from collections import Counter

    headers = _get_headers()

    # 1. Fetch user info for total repos
    user_url = f"{GITHUB_API_BASE}/users/{username}"
    user_resp = requests.get(user_url, headers=headers, timeout=10)

    if user_resp.status_code == 404:
        logger.warning(f"GitHub user not found: {username}")
        return result
    elif user_resp.status_code in (403, 429):
        raise requests.RequestException(f"GitHub rate limit exceeded ({user_resp.status_code}) for user {username}")
    elif user_resp.status_code != 200:
        raise requests.RequestException(f"GitHub API returned {user_resp.status_code} for user {username}")

    result["total_repos"] = user_resp.json().get("public_repos", 0)

    # 2. Fetch top 5 recently updated repos for language statistics
    repos_url = f"{GITHUB_API_BASE}/users/{username}/repos?type=owner&sort=updated&per_page=5"
    repos_resp = requests.get(repos_url, headers=headers, timeout=10)

    if repos_resp.status_code in (403, 429):
        raise requests.RequestException(f"GitHub rate limit exceeded ({repos_resp.status_code}) for repos")
    elif repos_resp.status_code != 200:
        raise requests.RequestException(f"GitHub API returned {repos_resp.status_code} for repos")

    repos = repos_resp.json()
    lang_counter = Counter()

    if isinstance(repos, list):
        for repo in repos:
            if repo.get("fork"):
                continue
            lang = repo.get("language")
            if lang:
                lang_counter[lang] += 1

    # 3. Fetch public events to compute recent commits in a single API call
    events_url = f"{GITHUB_API_BASE}/users/{username}/events/public?per_page=100"
    events_resp = requests.get(events_url, headers=headers, timeout=10)

    if events_resp.status_code in (403, 429):
        raise requests.RequestException(f"GitHub rate limit exceeded ({events_resp.status_code}) for events")
    elif events_resp.status_code != 200:
        raise requests.RequestException(f"GitHub API returned {events_resp.status_code} for events")

    commits_count = 0
    events = events_resp.json()
    if isinstance(events, list):
        for event in events:
            if event.get("type") == "PushEvent":
                commits_count += len(event.get("payload", {}).get("commits", []))

    result["total_commits"] = commits_count
    result["languages"] = list(lang_counter.keys())
    if lang_counter:
        result["top_language"] = lang_counter.most_common(1)[0][0]

    return result


def fetch_github_stats(username: str) -> dict:
    """
    Fetch public GitHub statistics for a given username.

    Args:
        username: GitHub username

    Returns:
        Dict with:
            - total_repos: int
            - total_commits: int (estimated from public repos)
            - languages: list of programming languages used
            - top_language: most frequently used language
    """
    try:
        return _fetch_github_stats_cached(username)
    except requests.RequestException as e:
        logger.error(f"Error fetching GitHub stats for {username}: {e}")
        return {
            "total_repos": 0,
            "total_commits": 0,
            "languages": [],
            "top_language": None,
        }
    except Exception as e:
        logger.error(f"Unexpected error fetching GitHub stats for {username}: {e}")
        return {
            "total_repos": 0,
            "total_commits": 0,
            "languages": [],
            "top_language": None,
        }


# Forward cache controls for testing and cache management
fetch_github_stats.cache_clear = _fetch_github_stats_cached.cache_clear
fetch_github_stats.cache_info = _fetch_github_stats_cached.cache_info
