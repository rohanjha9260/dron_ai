# Testing Guide

## Backend & ML Tests
```powershell
# Backend lint, type-check, and pytest
cd backend
ruff check app tests alembic
mypy app
python -m pytest -v

# ML Engine & legacy API tests (from repo root)
cd ..
python -m pytest ml_engine/tests/test_ml.py app/tests/ -v
```

## Frontend Tests & Build
```powershell
cd frontend
npm run lint
npm test
npm run build
```
