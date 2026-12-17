"""GET /v1/metrics: how every number in the app is calculated (backlog E9-4).

Any signed-in person sees the definitions for organisation dashboards and reports; definitions of
the C2C staff and admin numbers are listed only for people who hold a C2C staff role. The
definitions are text, not data: nothing here reads anyone's records.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from c2c_api.core.deps import Actor, get_actor
from c2c_api.db.models import PlatformRoleAssignment
from c2c_api.modules.metrics.catalogue import CATALOGUE, Metric

router = APIRouter(prefix="/v1/metrics", tags=["metrics"])

STAFF_AREAS = {"staff", "admin"}


class MetricOut(BaseModel):
    id: str
    area: str
    name: str
    meaning: str
    formula: str
    source: str
    period: str | None
    shown_on: str


def _out(m: Metric) -> MetricOut:
    return MetricOut(**m.model_dump(exclude={"fields"}))


@router.get("", response_model=list[MetricOut])
async def list_metrics(actor: Actor = Depends(get_actor)) -> list[MetricOut]:
    staff = (
        await actor.session.execute(
            select(PlatformRoleAssignment.user_id).where(PlatformRoleAssignment.user_id == actor.user.id)
        )
    ).first() is not None
    await actor.session.commit()
    return [_out(m) for m in CATALOGUE if staff or m.area not in STAFF_AREAS]
