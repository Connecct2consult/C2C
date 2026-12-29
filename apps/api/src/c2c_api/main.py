"""FastAPI application factory."""

from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from c2c_api.core.config import get_settings
from c2c_api.core.errors import register_error_handlers
from c2c_api.core.headers import SecurityHeadersMiddleware
from c2c_api.core.logging import RequestIdMiddleware, configure_logging
from c2c_api.modules.admin.router import router as admin_router
from c2c_api.modules.approvals.router import router as approvals_router
from c2c_api.modules.billing.router import org_router as plans_org_router
from c2c_api.modules.billing.router import staff_router as plans_staff_router
from c2c_api.modules.business.router import router as business_router
from c2c_api.modules.files.router import router as files_router
from c2c_api.modules.finance.router import router as finance_router
from c2c_api.modules.health.router import router as health_router
from c2c_api.modules.identity.mfa import router as mfa_router
from c2c_api.modules.identity.router import router as identity_router
from c2c_api.modules.knowledge.router import router as knowledge_router
from c2c_api.modules.metrics.router import router as metrics_router
from c2c_api.modules.notifications.router import router as notifications_router
from c2c_api.modules.platform.router import router as platform_router
from c2c_api.modules.reports.router import router as reports_router
from c2c_api.modules.sales.router import router as sales_router
from c2c_api.modules.search.router import router as search_router
from c2c_api.modules.support.router import org_router as support_org_router
from c2c_api.modules.support.router import staff_router as support_staff_router
from c2c_api.modules.tasks.router import router as tasks_router
from c2c_api.modules.team.office import router as office_router
from c2c_api.modules.team.router import router as team_router
from c2c_api.modules.tenancy.router import router as tenancy_router
from c2c_api.modules.website.router import platform_router as website_platform_router
from c2c_api.modules.website.router import public_router as website_public_router

if TYPE_CHECKING:
    from sentry_sdk._types import DataCollectionUserOptions


def _init_sentry(dsn: str, environment: str, traces_sample_rate: float) -> None:
    """Error reports to Sentry. Client data must not leave in reports: no user identity, cookies,
    request bodies, query values, SQL values, AI prompts or replies, or stack frame variables."""
    import sentry_sdk

    data_collection: DataCollectionUserOptions = {
        "user_info": False,
        "cookies": {"mode": "off"},
        "http_bodies": [],
        "url_query_params": {"mode": "off"},
        "database_query_data": False,
        "gen_ai": {"inputs": False, "outputs": False},
        "mcp": {"inputs": False, "outputs": False},
        "stack_frame_variables": False,
    }
    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        traces_sample_rate=traces_sample_rate,
        max_request_body_size="never",
        data_collection=data_collection,
    )


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.sentry_dsn is not None:
        _init_sentry(settings.sentry_dsn.get_secret_value(), settings.environment, settings.sentry_traces_sample_rate)
    app = FastAPI(
        title="Connect2Consult API",
        version="0.1.0",
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.environment == "production")
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(identity_router)
    app.include_router(mfa_router)
    app.include_router(tenancy_router)
    app.include_router(business_router)
    app.include_router(files_router)
    app.include_router(finance_router)
    app.include_router(knowledge_router)
    app.include_router(reports_router)
    app.include_router(metrics_router)
    app.include_router(platform_router)
    app.include_router(plans_staff_router)
    app.include_router(plans_org_router)
    app.include_router(sales_router)
    app.include_router(support_org_router)
    app.include_router(support_staff_router)
    app.include_router(admin_router)
    app.include_router(notifications_router)
    app.include_router(search_router)
    app.include_router(tasks_router)
    app.include_router(approvals_router)
    app.include_router(team_router)
    app.include_router(office_router)
    app.include_router(website_public_router)
    app.include_router(website_platform_router)
    return app


app = create_app()
