"""FastAPI application factory."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import get_settings
from src.models import init_db
from .routes import router
from .dashboard import router as dashboard_router


def setup_logging():
    """Configure application logging."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    setup_logging()
    logging.info("Starting Federal Contracts Catalog API")
    init_db()
    yield
    # Shutdown
    logging.info("Shutting down Federal Contracts Catalog API")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        Configured FastAPI application
    """
    settings = get_settings()

    app = FastAPI(
        title="Federal Contracts Catalog API",
        description="""
        API for tracking and analyzing federal contract opportunities.

        ## Features
        - Query expiring contracts with advanced filters
        - View prioritized capture targets
        - Access vendor and agency data
        - Generate capture briefs with AI assistance
        - Receive automated email summaries
        """,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.app_env == "development" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API routes
    app.include_router(router, prefix="/api/v1")

    # Include dashboard routes
    app.include_router(dashboard_router)

    # Mount static files for dashboard
    try:
        app.mount("/static", StaticFiles(directory="static"), name="static")
    except RuntimeError:
        # Static directory may not exist yet
        pass

    return app
