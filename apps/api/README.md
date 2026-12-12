# c2c-api

FastAPI modular monolith. See the root README and `docs/ENVIRONMENT_SETUP.md`.

```bash
uv sync
uv run python -m pytest            # unit + DB tests (embedded PostgreSQL via pgserver, or TEST_DATABASE_URL)
uv run python -m ruff check src tests migrations
MIGRATION_DATABASE_URL=... uv run python -m alembic upgrade head
uv run python -m uvicorn c2c_api.main:app --reload
```

Use `python -m <tool>` rather than the `.exe` launchers: Windows Smart App Control blocks the launchers on the
founder's machine (DECISION_LOG D-22).

## Layout
- `src/c2c_api/core/` — settings, DB session + tenant context, JWT verification, permissions, audit, errors
- `src/c2c_api/modules/` — `health`, `identity` (`/v1/me`), `tenancy` (orgs, members, invitations)
- `migrations/versions/0001_foundation.py` — schema `c2c`, RLS policies, grants, seed roles/permissions
