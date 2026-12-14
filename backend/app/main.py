from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.database.session import close_database_engine, get_session_factory
from app.schemas.health import HealthResponse
from app.services.health_service import get_health_status

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Application startup and shutdown lifecycle."""
    logger.info("Starting %s (%s) in %s mode", settings.APP_NAME, settings.APP_VERSION, settings.APP_ENV)
    # Warm up SQLAlchemy engine/driver once on startup to prevent concurrent threadpool import races
    try:
        get_session_factory()
    except Exception as exc:
        logger.warning("Database engine pre-initialization deferred: %s", exc.__class__.__name__)
    yield
    close_database_engine()
    logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    application = FastAPI(
        title=settings.APP_NAME,
        description="An Intelligent, Conference-Aware Research Paper Pre-Submission Analysis and Improvement System.",
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    @application.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check() -> HealthResponse:
        """Health-check endpoint reporting service and PostgreSQL status."""
        return get_health_status()

    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    return application


app = create_app()
