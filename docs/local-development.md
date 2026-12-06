# Local Development Guide

## Prerequisites
- Python `3.11.x`
- Node.js `20.9+` / `npm`
- Optional: Docker (`docker-compose.yml` provisions PostgreSQL 16 + Redis 7 + Backend + Celery Worker + Frontend)

## Install Dependencies

```powershell
# Backend Python dependencies (from repository root)
pip install -e ./backend

# Frontend Node dependencies (from repository root)
cd frontend
npm install
```

## Running Locally

Open two separate terminals at the repository root:

```powershell
# Terminal 1 — Backend API (from repository root)
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Celery Worker (optional, requires Redis, from backend/)
celery -A app.workers.celery_app worker --loglevel=info
```

```powershell
# Terminal 3 — Frontend UI (open a separate terminal at repository root)
cd frontend
npm run dev
```
