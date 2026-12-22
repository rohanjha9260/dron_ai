"""Pydantic v2 schemas for developer telemetry sync and external platform integrations."""

from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class MetricsSyncRequest(BaseModel):
    """Trigger telemetry sync for GitHub and/or LeetCode handles."""

    github_handle: str | None = Field(
        default=None,
        validation_alias=AliasChoices("github_handle", "github_username"),
        max_length=255,
    )
    leetcode_username: str | None = Field(default=None, max_length=255)


class IntegrationLinkGitHubRequest(BaseModel):
    """Link/sync a GitHub handle."""

    github_username: str = Field(
        validation_alias=AliasChoices("github_username", "github_handle"),
        min_length=1,
        max_length=255,
    )


class IntegrationLinkLeetCodeRequest(BaseModel):
    """Link/sync a LeetCode handle."""

    leetcode_username: str = Field(min_length=1, max_length=255)


class ProviderMetricRead(BaseModel):
    """Provider telemetry snapshot including explicit availability state."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    status: str
    total_commits: int
    public_repos: int
    github_stars: int
    problems_solved: int
    easy_solved: int
    medium_solved: int
    hard_solved: int
    contest_rating: float
    languages_json: dict[str, Any] | None = None
    raw_payload_json: dict[str, Any] | None = None
    last_error: str | None = None
    fetched_at: datetime | None = None


class TelemetryResponse(BaseModel):
    """Consolidated telemetry status and provider snapshots."""

    success: bool = True
    github_handle: str | None
    leetcode_username: str | None
    github_status: str
    leetcode_status: str
    last_synced_at: datetime | None
    dsa_score: float
    github: ProviderMetricRead | None = None
    leetcode: ProviderMetricRead | None = None


class IntegrationStatusResponse(BaseModel):
    """External integration account link status summary."""

    success: bool = True
    github_username: str | None
    leetcode_username: str | None
    linkedin_url: str | None
    github_status: str
    leetcode_status: str
    last_synced_at: datetime | None


class MetricsAsyncTaskResponse(BaseModel):
    """Background Celery/in-process telemetry task status payload."""

    success: bool = True
    task_id: str
    status: str
    mode: str = "celery"
    result: dict[str, Any] | None = None
    error: str | None = None
