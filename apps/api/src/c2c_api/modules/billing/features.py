"""What a plan can include. A feature is listed only when the API really checks it."""

from typing import Literal

from sqlalchemy import text

from c2c_api.core.deps import OrgContext
from c2c_api.core.errors import Forbidden

Feature = Literal["ai_requests", "files", "reports"]

_NAMES: dict[Feature, str] = {
    "ai_requests": "new requests to the AI employees",
    "files": "adding files",
    "reports": "new reports",
}


async def require_feature(ctx: OrgContext, feature: Feature) -> None:
    """Refuses new work the company's plan does not include. What it already has stays readable.
    A company without a plan may use everything."""
    if not (await ctx.session.execute(text("SELECT c2c.plan_allows(:f)"), {"f": feature})).scalar():
        raise Forbidden(
            f"Your plan does not include {_NAMES[feature]}. Contact C2C to change your plan.", code="not_in_plan"
        )
