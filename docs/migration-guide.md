# SQLite to PostgreSQL Migration Guide

Use `scripts/migration/sqlite_to_postgres.py` to idempotently merge `instance/dron_ai.db` and `app/instance/dron_ai.db` into PostgreSQL:

```powershell
# Dry-run verification
python scripts/migration/sqlite_to_postgres.py --dry-run

# Apply migration (uses Settings.DATABASE_SYNC_URL by default)
python scripts/migration/sqlite_to_postgres.py

# Verify row counts and foreign-key integrity
python scripts/migration/sqlite_to_postgres.py --verify-only
```
