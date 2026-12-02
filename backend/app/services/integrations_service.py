"""Async GitHub and LeetCode telemetry clients with explicit availability semantics."""

import logging
import os
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
LEETCODE_GRAPHQL_URL = "https://leetcode.com/graphql"

_GITHUB_GRAPHQL_QUERY = """
query($login: String!) {
  viewer {
    login
    repositories(privacy: PRIVATE) { totalCount }
  }
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions }
    }
  }
}
"""

_LC_PROFILE_QUERY = """
query getUserProfile($username: String!) {
    matchedUser(username: $username) {
        username
        profile { realName ranking reputation }
        submitStats { acSubmissionNum { difficulty count } }
    }
}
"""

_LC_CONTEST_QUERY = """
query userContestRankingInfo($username: String!) {
    userContestRanking(username: $username) {
        rating globalRanking totalParticipants attendedContestsCount topPercentage
    }
}
"""


def _github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "DronAI-Platform/2.0",
    }
    pat = (os.getenv("GITHUB_PAT") or "").strip()
    if pat and pat not in (
        "your-github-personal-access-token",
        "your_token",
        "your_pat_here",
        "None",
    ):
        headers["Authorization"] = f"Bearer {pat}"
    return headers


class IntegrationsService:
    """Async httpx clients for GitHub REST/GraphQL and LeetCode GraphQL APIs."""

    def __init__(
        self,
        *,
        http_client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self._http_client_factory = http_client_factory or (
            lambda: httpx.AsyncClient(timeout=10.0)
        )

    async def fetch_github_stats(self, username: str) -> dict[str, Any]:
        """Fetch GitHub metrics and return explicit ``status`` instead of masking errors."""
        handle = username.strip()
        if not handle:
            return {"status": "unlinked", "error": "Missing GitHub handle"}

        headers = _github_headers()
        async with self._http_client_factory() as client:
            try:
                user_resp = await client.get(f"{GITHUB_API_BASE}/users/{handle}", headers=headers)
                if user_resp.status_code == 401 and "Authorization" in headers:
                    headers = {k: v for k, v in headers.items() if k != "Authorization"}
                    user_resp = await client.get(
                        f"{GITHUB_API_BASE}/users/{handle}", headers=headers
                    )
            except httpx.HTTPError as exc:
                logger.warning("GitHub request error for %s: %s", handle, exc)
                return {"status": "unavailable", "error": str(exc)}

            if user_resp.status_code == 404:
                return {"status": "not_found", "error": f"GitHub user '{handle}' not found"}
            if user_resp.status_code in (403, 429):
                return {"status": "rate_limited", "error": "GitHub API rate limit exceeded"}
            if user_resp.status_code != 200:
                return {
                    "status": "unavailable",
                    "error": f"GitHub API returned status {user_resp.status_code}",
                }

            try:
                user_data = user_resp.json()
            except ValueError as exc:
                return {"status": "unavailable", "error": f"Invalid JSON from GitHub: {exc}"}

            public_repos = int(user_data.get("public_repos", 0) or 0)
            followers = int(user_data.get("followers", 0) or 0)

            lang_counter: Counter[str] = Counter()
            commits_count = 0
            stars_count = 0
            forks_count = 0

            try:
                repos_resp = await client.get(
                    f"{GITHUB_API_BASE}/users/{handle}/repos?type=owner&sort=updated&per_page=15",
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                logger.warning("GitHub repo scan failed for %s: %s", handle, exc)
                return {"status": "unavailable", "error": str(exc)}

            if repos_resp.status_code in (403, 429):
                return {"status": "rate_limited", "error": "GitHub API rate limit exceeded"}
            if repos_resp.status_code != 200:
                return {
                    "status": "unavailable",
                    "error": f"GitHub repos API returned status {repos_resp.status_code}",
                }

            try:
                repos = repos_resp.json()
            except ValueError as exc:
                return {"status": "unavailable", "error": f"Invalid repos JSON from GitHub: {exc}"}
            if not isinstance(repos, list):
                return {"status": "unavailable", "error": "Unexpected GitHub repos response"}

            one_year_ago = (datetime.now(UTC) - timedelta(days=365)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            for repo in repos:
                if repo.get("fork"):
                    continue
                stars_count += int(repo.get("stargazers_count", 0) or 0)
                forks_count += int(repo.get("forks_count", 0) or 0)
                lang = repo.get("language")
                if lang:
                    lang_counter[str(lang)] += 1
                repo_name = repo.get("name")
                if not repo_name:
                    continue
                try:
                    c_resp = await client.get(
                        f"{GITHUB_API_BASE}/repos/{handle}/{repo_name}/commits"
                        f"?author={handle}&since={one_year_ago}&per_page=100",
                        headers=headers,
                        timeout=5.0,
                    )
                except httpx.HTTPError as exc:
                    logger.warning(
                        "GitHub commit scan failed for %s/%s: %s", handle, repo_name, exc
                    )
                    return {"status": "unavailable", "error": str(exc)}
                if c_resp.status_code in (403, 429):
                    return {"status": "rate_limited", "error": "GitHub API rate limit exceeded"}
                if c_resp.status_code == 409:
                    # Empty GitHub repository has 0 commits
                    continue
                if c_resp.status_code != 200:
                    return {
                        "status": "unavailable",
                        "error": f"GitHub commits API returned status {c_resp.status_code}",
                    }
                try:
                    commits_data = c_resp.json()
                except ValueError as exc:
                    return {
                        "status": "unavailable",
                        "error": f"Invalid commits JSON from GitHub: {exc}",
                    }
                if not isinstance(commits_data, list):
                    return {"status": "unavailable", "error": "Unexpected GitHub commits payload"}
                commits_count += len(commits_data)

            graphql_data = await self._fetch_github_graphql(client, handle, headers)
            if graphql_data.get("private_repos"):
                public_repos += int(graphql_data["private_repos"])

            top_language = lang_counter.most_common(1)[0][0] if lang_counter else None
            return {
                "status": "available",
                "error": None,
                "is_sampled": True,
                "sample_scope": "top_15_repos_100_commits_each",
                "total_commits": commits_count,
                "public_repos": public_repos,
                "github_stars": stars_count,
                "total_forks": forks_count,
                "followers": followers,
                "avatar_url": user_data.get("avatar_url"),
                "name": user_data.get("name"),
                "bio": user_data.get("bio"),
                "languages": list(lang_counter.keys()),
                "top_language": top_language,
                "language_distribution": dict(lang_counter),
                "total_contributions": graphql_data.get("total_contributions"),
                "contributions_visibility": graphql_data.get(
                    "contributions_visibility", "public"
                ),
            }

    async def _fetch_github_graphql(
        self, client: httpx.AsyncClient, username: str, headers: dict[str, str]
    ) -> dict[str, Any]:
        if "Authorization" not in headers:
            return {}
        try:
            resp = await client.post(
                f"{GITHUB_API_BASE}/graphql",
                json={"query": _GITHUB_GRAPHQL_QUERY, "variables": {"login": username}},
                headers=headers,
                timeout=8.0,
            )
            if resp.status_code != 200:
                return {}
            data = resp.json().get("data", {})
            user_data = data.get("user")
            viewer_data = data.get("viewer")
            out: dict[str, Any] = {}
            if user_data:
                cal = user_data.get("contributionsCollection", {}).get(
                    "contributionCalendar", {}
                )
                out["total_contributions"] = cal.get("totalContributions")
            is_own = bool(
                viewer_data and str(viewer_data.get("login", "")).lower() == username.lower()
            )
            out["contributions_visibility"] = (
                "authenticated_owner" if is_own else "public_or_opted_in"
            )
            if is_own and viewer_data:
                out["private_repos"] = viewer_data.get("repositories", {}).get("totalCount", 0)
            return out
        except (httpx.HTTPError, ValueError):
            return {}

    async def fetch_leetcode_stats(self, username: str) -> dict[str, Any]:
        """Fetch LeetCode metrics via GraphQL with explicit status semantics."""
        handle = username.strip()
        if not handle:
            return {"status": "unlinked", "error": "Missing LeetCode username"}

        headers = {"Content-Type": "application/json", "User-Agent": "DronAI-Platform/2.0"}
        async with self._http_client_factory() as client:
            try:
                r1 = await client.post(
                    LEETCODE_GRAPHQL_URL,
                    json={"query": _LC_PROFILE_QUERY, "variables": {"username": handle}},
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                return {"status": "unavailable", "error": str(exc)}

            if r1.status_code != 200:
                return {
                    "status": "unavailable",
                    "error": f"LeetCode API returned status {r1.status_code}",
                }
            try:
                body1 = r1.json()
            except ValueError as exc:
                return {"status": "unavailable", "error": f"Invalid JSON from LeetCode: {exc}"}
            if not isinstance(body1, dict) or body1.get("errors"):
                return {
                    "status": "unavailable",
                    "error": "LeetCode GraphQL query returned errors",
                }
            data1 = body1.get("data")
            if not isinstance(data1, dict):
                return {"status": "unavailable", "error": "LeetCode GraphQL missing data object"}

            matched_user = data1.get("matchedUser")
            if matched_user is None:
                return {"status": "not_found", "error": f"LeetCode user '{handle}' not found"}

            profile = matched_user.get("profile") or {}
            stats = matched_user.get("submitStats", {}).get("acSubmissionNum", [])
            totals = {"All": 0, "Easy": 0, "Medium": 0, "Hard": 0}
            for item in stats:
                diff = str(item.get("difficulty", ""))
                if diff in totals:
                    totals[diff] = int(item.get("count", 0) or 0)

            contest_rating = 0.0
            ranking = int(profile.get("ranking") or 0)
            attended_contests = 0
            top_percentage = 0.0
            try:
                r2 = await client.post(
                    LEETCODE_GRAPHQL_URL,
                    json={"query": _LC_CONTEST_QUERY, "variables": {"username": handle}},
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                return {
                    "status": "unavailable",
                    "error": f"LeetCode contest ranking request failed: {exc}",
                }
            if r2.status_code != 200:
                return {
                    "status": "unavailable",
                    "error": f"LeetCode contest API returned status {r2.status_code}",
                }
            try:
                body2 = r2.json()
            except ValueError as exc:
                return {
                    "status": "unavailable",
                    "error": f"Invalid contest JSON from LeetCode: {exc}",
                }
            if not isinstance(body2, dict) or body2.get("errors"):
                return {
                    "status": "unavailable",
                    "error": "LeetCode contest GraphQL query returned errors",
                }
            data2 = body2.get("data")
            if not isinstance(data2, dict):
                return {
                    "status": "unavailable",
                    "error": "LeetCode contest GraphQL missing data object",
                }
            contest_info = data2.get("userContestRanking")
            if contest_info:
                contest_rating = float(contest_info.get("rating") or 0.0)
                if contest_info.get("globalRanking"):
                    ranking = int(contest_info["globalRanking"])
                attended_contests = int(contest_info.get("attendedContestsCount") or 0)
                top_percentage = float(contest_info.get("topPercentage") or 0.0)

            return {
                "status": "available",
                "error": None,
                "problems_solved": totals["All"],
                "easy_solved": totals["Easy"],
                "medium_solved": totals["Medium"],
                "hard_solved": totals["Hard"],
                "contest_rating": contest_rating,
                "ranking": ranking,
                "real_name": profile.get("realName"),
                "reputation": int(profile.get("reputation") or 0),
                "attended_contests": attended_contests,
                "top_percentage": top_percentage,
            }
