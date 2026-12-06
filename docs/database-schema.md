# Database Schema Overview

Managed with SQLAlchemy 2.0 (`backend/app/models/`) and Alembic (`backend/alembic/`).

## Core Domains
- **Identity & Multi-Tenancy**: `colleges`, `users`, `roles`, `user_roles`, `refresh_sessions`, `verification_tokens`, `audit_logs`.
- **Student Profile & Academics**: `student_profiles`, `academic_records` (unique `(student_id, semester)`).
- **External Telemetry & Skills**: `platform_accounts` (GitHub/LeetCode handles & sync status), `platform_metrics` (per-provider status: `available`, `stale`, `rate_limited`, `unavailable`), `skill_assessments` (canonical 10-D skill vector).
- **Predictions & Career Guidance**: `predictions`, `prediction_explanations` (SHAP & feature importance JSON), `career_paths`, `career_matches`, `roadmaps` (partial unique active index `uq_roadmaps_active_student_target`), `roadmap_tasks`.
- **Mock Interviews**: `interview_sessions`, `interview_responses`.
