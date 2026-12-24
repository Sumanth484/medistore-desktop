"""FastAPI application entry point."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.api.alerts import router as alerts_router
from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.backups import router as backups_router
from app.api.billing import router as billing_router
from app.api.cash_shifts import router as cash_shifts_router
from app.api.catalogue import router as catalogue_router
from app.api.customers import router as customers_router
from app.api.errors import register_error_handlers
from app.api.hardening import HardeningMiddleware
from app.api.health import router as health_router
from app.api.number_series import router as number_series_router
from app.api.printer import router as printer_router
from app.api.printer import sales_router as printer_sales_router
from app.api.purchases import purchases_router, suppliers_router
from app.api.reports import router as reports_router
from app.api.roles import router as roles_router
from app.api.settings import router as settings_router
from app.api.setup import router as setup_router
from app.api.stock import router as stock_router
from app.api.system import router as system_router
from app.api.tax_rates import router as tax_rates_router
from app.api.users import router as users_router
from app.common.request_id import RequestIdMiddleware
from app.config import Settings, get_settings
from app.db.engine import create_db_engine
from app.db.migrate import upgrade_to_head
from app.domain.permissions import seed_default_roles
from app.jobs.scheduler import JobScheduler, start_scheduler
from app.licensing.enforcement import LicensingWriteGuardMiddleware
from app.licensing.state import local_status
from app.logging_setup import configure_logging

APP_NAME = "Medistore"
APP_VERSION = "0.1.0"
logger = logging.getLogger("medistore")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI app. Startup runs migrations, opens the database and seeds roles."""
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved)
        logger.info("Backend starting, version %s", resolved.app_version)
        upgrade_to_head(resolved)
        engine = create_db_engine(resolved)
        with Session(engine) as seed_session:
            seed_default_roles(seed_session)
        app.state.settings = resolved
        app.state.engine = engine
        with Session(engine) as licence_session:
            app.state.licensing_status = local_status(
                licence_session,
                resolved.trial_days,
                settings=resolved,
            )
        scheduler: JobScheduler | None = start_scheduler(resolved, engine)
        app.state.scheduler = scheduler
        logger.info("Backend ready")
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.stop()
            engine.dispose()
            logger.info("Backend stopped")

    app = FastAPI(
        title=f"{resolved.app_name} API",
        version=resolved.app_version,
        lifespan=lifespan,
    )
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(setup_router)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(roles_router)
    app.include_router(audit_router)
    app.include_router(settings_router)
    app.include_router(catalogue_router)
    app.include_router(tax_rates_router)
    app.include_router(number_series_router)
    app.include_router(stock_router)
    app.include_router(suppliers_router)
    app.include_router(purchases_router)
    app.include_router(billing_router)
    app.include_router(printer_router)
    app.include_router(printer_sales_router)
    app.include_router(customers_router)
    app.include_router(cash_shifts_router)
    app.include_router(alerts_router)
    app.include_router(reports_router)
    app.include_router(backups_router)
    app.include_router(system_router)
    if (resolved.frontend_dist_dir / "index.html").is_file():
        app.mount(
            "/",
            StaticFiles(directory=resolved.frontend_dist_dir, html=True),
            name="frontend",
        )
    app.add_middleware(HardeningMiddleware)
    app.add_middleware(LicensingWriteGuardMiddleware)
    return app


app = create_app()
