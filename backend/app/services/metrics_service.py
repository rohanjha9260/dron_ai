"""Developer telemetry orchestration and snapshot read service."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.repositories.auth_repository import AuthRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.user_repository import UserRepository
from app.schemas.metrics import ProviderMetricRead
from app.services.integrations_service import IntegrationsService


class MetricsService:
    """Service coordinating GitHub & LeetCode telemetry sync and persisted snapshots."""

    def __init__(
        self,
        db: AsyncSession,
        *,
        integrations: IntegrationsService | None = None,
    ) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.metrics = MetricsRepository(db)
        self.auth = AuthRepository(db)
        self.integrations = integrations or IntegrationsService()

    async def sync_metrics(
        self,
        student_id: uuid.UUID,
        *,
        github_handle: str | None = None,
        leetcode_username: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        """Fetch live GitHub/LeetCode data and update SkillAssessment only on valid responses."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        account = await self.metrics.get_or_create_platform_account(student_id)
        skills = await self.metrics.get_or_create_skill_assessment(student_id)

        gh = (github_handle or "").strip() or (account.github_username or "").strip()
        lc = (leetcode_username or "").strip() or (account.leetcode_username or "").strip()
        if not gh and not lc:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="At least one handle/username is required",
            )

        coros = []
        labels = []
        if gh:
            labels.append("github")
            coros.append(self.integrations.fetch_github_stats(gh))
        if lc:
            labels.append("leetcode")
            coros.append(self.integrations.fetch_leetcode_stats(lc))

        fetched = dict(zip(labels, await asyncio.gather(*coros), strict=True))
        now = datetime.now(UTC)

        if "github" in fetched:
            gh_data = fetched["github"]
            gh_status = str(gh_data["status"])
            account.github_username = gh
            account.github_status = "linked" if gh_status == "available" else gh_status
            if gh_status == "available":
                account.last_synced_at = now
                skills.total_commits = int(gh_data.get("total_commits", 0))
            await self.metrics.record_platform_metric(
                student_id=student_id,
                provider="github",
                status=gh_status,
                total_commits=int(gh_data.get("total_commits", 0)),
                public_repos=int(gh_data.get("public_repos", 0)),
                github_stars=int(gh_data.get("github_stars", 0)),
                languages_json=gh_data.get("language_distribution"),
                raw_payload_json={
                    "handle": gh,
                    "is_sampled": gh_data.get("is_sampled", True),
                    "sample_scope": gh_data.get("sample_scope"),
                    "repos": gh_data.get("public_repos", 0),
                    "languages": gh_data.get("languages", []),
                    "top_language": gh_data.get("top_language"),
                    "forks": gh_data.get("total_forks", 0),
                    "followers": gh_data.get("followers", 0),
                    "avatar_url": gh_data.get("avatar_url"),
                    "name": gh_data.get("name"),
                    "bio": gh_data.get("bio"),
                    "total_contributions": gh_data.get("total_contributions"),
                    "contributions_visibility": gh_data.get("contributions_visibility"),
                }
                if gh_status == "available"
                else {"handle": gh},
                last_error=gh_data.get("error"),
                fetched_at=now,
            )

        if "leetcode" in fetched:
            lc_data = fetched["leetcode"]
            lc_status = str(lc_data["status"])
            account.leetcode_username = lc
            account.leetcode_status = "linked" if lc_status == "available" else lc_status
            if lc_status == "available":
                account.last_synced_at = now
                solved = int(lc_data.get("problems_solved", 0))
                skills.problems_solved = solved
                rating = float(lc_data.get("contest_rating", 0.0))
                if rating > 0.0:
                    skills.contest_rating = rating
                if solved > 0:
                    calculated_dsa = min(100.0, solved / 3.0)
                    skills.dsa_score = max(skills.dsa_score, round(calculated_dsa, 1))
            await self.metrics.record_platform_metric(
                student_id=student_id,
                provider="leetcode",
                status=lc_status,
                problems_solved=int(lc_data.get("problems_solved", 0)),
                easy_solved=int(lc_data.get("easy_solved", 0)),
                medium_solved=int(lc_data.get("medium_solved", 0)),
                hard_solved=int(lc_data.get("hard_solved", 0)),
                contest_rating=float(lc_data.get("contest_rating", 0.0)),
                raw_payload_json={
                    "handle": lc,
                    "ranking": lc_data.get("ranking", 0),
                    "real_name": lc_data.get("real_name"),
                    "reputation": lc_data.get("reputation", 0),
                    "attended_contests": lc_data.get("attended_contests", 0),
                    "top_percentage": lc_data.get("top_percentage", 0.0),
                }
                if lc_status == "available"
                else {"handle": lc},
                last_error=lc_data.get("error"),
                fetched_at=now,
            )

        await self.auth.record_audit(
            action="metrics.synced",
            actor_user_id=student_id,
            college_id=user.college_id,
            resource_type="platform_metric",
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={k: v["status"] for k, v in fetched.items()},
        )
        await self.db.commit()
        return await self.get_telemetry(student_id)

    async def get_telemetry(self, student_id: uuid.UUID) -> dict[str, Any]:
        """Return persisted telemetry snapshots cleanly with stale fallback on errors."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        account = await self.metrics.get_or_create_platform_account(student_id)
        skills = await self.metrics.get_or_create_skill_assessment(student_id)

        gh_metric = await self._resolve_provider_snapshot(
            student_id, "github", current_handle=account.github_username
        )
        lc_metric = await self._resolve_provider_snapshot(
            student_id, "leetcode", current_handle=account.leetcode_username
        )
        await self.db.commit()

        return {
            "github_handle": account.github_username,
            "leetcode_username": account.leetcode_username,
            "github_status": gh_metric.status if gh_metric else account.github_status,
            "leetcode_status": lc_metric.status if lc_metric else account.leetcode_status,
            "last_synced_at": account.last_synced_at,
            "dsa_score": skills.dsa_score,
            "github": gh_metric,
            "leetcode": lc_metric,
        }

    async def get_integrations_status(self, student_id: uuid.UUID) -> dict[str, Any]:
        """Return linked platform handles and provider sync status."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")
        account = await self.metrics.get_or_create_platform_account(student_id)
        await self.db.commit()
        return {
            "github_username": account.github_username,
            "leetcode_username": account.leetcode_username,
            "linkedin_url": account.linkedin_url,
            "github_status": account.github_status,
            "leetcode_status": account.leetcode_status,
            "last_synced_at": account.last_synced_at,
        }

    async def _resolve_provider_snapshot(
        self,
        student_id: uuid.UUID,
        provider: str,
        *,
        current_handle: str | None,
    ) -> ProviderMetricRead | None:
        latest = await self.metrics.get_latest_metric(student_id, provider)
        if latest is None:
            return None
        latest_handle = (latest.raw_payload_json or {}).get("handle")
        if (
            current_handle
            and latest_handle
            and str(latest_handle).strip().lower() != current_handle.strip().lower()
        ):
            return None
        if latest.status == "available":
            return ProviderMetricRead.model_validate(latest)
        # Surface prior valid snapshot cleanly as stale only if it belongs to the active handle
        prior_good = await self.metrics.get_latest_metric(
            student_id, provider, only_available=True
        )
        if prior_good is not None:
            prior_handle = (prior_good.raw_payload_json or {}).get("handle")
            if (
                current_handle
                and prior_handle
                and str(prior_handle).strip().lower() != current_handle.strip().lower()
            ):
                return ProviderMetricRead.model_validate(latest)
            return ProviderMetricRead.model_validate(prior_good).model_copy(
                update={"status": "stale", "last_error": latest.last_error}
            )
        return ProviderMetricRead.model_validate(latest)
