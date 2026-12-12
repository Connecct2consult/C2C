from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from c2c_api.core.db import get_engine
from c2c_api.core.ratelimit import get_redis

router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness() -> JSONResponse:
    checks: dict[str, str] = {}
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # report, don't crash: this endpoint exists to surface failures
        checks["database"] = f"unavailable: {type(exc).__name__}"
    redis = get_redis()
    if redis is not None:
        try:
            await redis.ping()  # type: ignore[misc]
            checks["redis"] = "ok"
        except Exception as exc:
            checks["redis"] = f"unavailable: {type(exc).__name__}"
    healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {"status": "ok" if healthy else "degraded", "checks": checks}, status_code=200 if healthy else 503
    )
