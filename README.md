# Dron-AI — Student Career & Placement Intelligence Platform

Dron-AI integrates academic performance, GitHub & LeetCode developer telemetry, and explainable Machine Learning (`XGBoost`, `SHAP`, `RandomForest`, `Cosine Similarity`) to predict placement readiness, match career paths, and generate phased learning roadmaps.

## Architecture

- **Frontend (`frontend/`)**: Next.js 16 (App Router, TypeScript, Tailwind CSS), TanStack Query, Zustand, Zod, Recharts, and Vitest + React Testing Library.
- **Backend (`backend/`)**: FastAPI, Pydantic v2, async SQLAlchemy 2.0, Alembic, Argon2id + HttpOnly cookie/CSRF auth, Redis rate-limiting/caching, and Celery background workers.
- **ML Engine (`ml_engine/`)**: 13-D feature engineering, SHA-256 verified models (`xgboost_placement.pkl`, `scaler.pkl`, `marks_predictor.pkl`), `<5ms` single-row inference SLA, SHAP explainability, and MLflow/local lineage tracking.
- **Migration (`scripts/migration/sqlite_to_postgres.py`)**: Idempotent SQLite → PostgreSQL data migration with FK verification.

## Quick Start

See [Local Development](docs/local-development.md) for full environment prerequisites.

```powershell
# Terminal 1 — Backend API (from repo root)
pip install -e ./backend
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend UI (open a new terminal at the repo root)
cd frontend
npm install
npm run dev
```

Or run the full stack via Docker Compose:
```powershell
docker compose up --build
```

## Documentation

- [System Architecture](docs/architecture.md)
- [Database Schema](docs/database-schema.md)
- [API Documentation](docs/api-documentation.md)
- [Authentication & Security](docs/authentication.md)
- [ML Engine](docs/ml-engine.md)
- [SQLite → PostgreSQL Migration](docs/migration-guide.md)
- [Local Development](docs/local-development.md)
- [Testing Guide](docs/testing-guide.md)
