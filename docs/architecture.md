# Dron-AI System Architecture

Dron-AI is a student career intelligence and placement readiness platform built on a decoupled modern stack:

- **Frontend (`frontend/`)**: Next.js 16 (App Router, TypeScript, Tailwind CSS), TanStack Query, Zustand, Zod, and Recharts. Communicates with FastAPI via HttpOnly cookies and CSRF headers (`X-CSRF-Token`).
- **Backend API (`backend/`)**: FastAPI + Pydantic v2 + async SQLAlchemy 2.0 (`/api/v1/*`), centralized error handling, request ID correlation, and Redis-backed rate limiting & caching.
- **Background Workers (`backend/app/workers/`)**: Celery + Redis broker/backend for async telemetry sync, SHAP batch generation, roadmap generation, and hourly stale telemetry refreshes.
- **ML Engine (`ml_engine/`)**: Modular subpackages (`preprocessing/`, `training/`, `inference/`, `recommenders/`, `explainability/`, `evaluation/`, `artifacts/`, `versioning/`) with SHA-256 artifact verification, `<5ms` single-row placement inference SLA, SHAP explanations, and MLflow/local lineage tracking.
- **Database (`PostgreSQL 16` + `Alembic`)**: UUID primary keys, UTC timestamps, college multi-tenancy, RBAC, and `JSONB` payloads.
