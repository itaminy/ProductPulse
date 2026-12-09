from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from backend.app.api.routes import router
from backend.app.core.config import Settings
from backend.app.core.database import Database
from backend.app.dependencies.database import DatabaseDependency
from backend.app.exceptions.handlers import ApiError, api_error, http_error, validation_error
from backend.app.middleware.requests import LOG, RequestMiddleware
from backend.app.schemas.responses import ErrorResponse, Status
from database.models import Base


REQUIRED_RELATIONS = (
    *(f"public.{name}" for name in Base.metadata.tables),
    "etl.runs", "etl.sources", "etl.quality", "etl.quarantine", "etl.affected_periods", "etl.signup_attempts",
    "public.alembic_version",
)


def create_app(settings: Settings | None = None):
    config = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(application):
        LOG.setLevel(config.log_level)
        if config.development:
            LOG.info("ProductPulse local development mode")
        database = Database(config)
        application.state.database = database
        try:
            yield
        finally:
            database.dispose()

    application = FastAPI(title="ProductPulse API", version="1.0.0", lifespan=lifespan,
                          description="Read-only product analytics and ETL monitoring.")
    application.add_exception_handler(ApiError, api_error)
    application.add_exception_handler(RequestValidationError, validation_error)
    application.add_exception_handler(HTTPException, http_error)
    application.add_middleware(RequestMiddleware)
    application.add_middleware(
        CORSMiddleware, allow_origins=config.cors_origins,
        allow_credentials=config.cors_allow_credentials, allow_methods=["GET"],
        allow_headers=["Accept", "Content-Type"], expose_headers=["Content-Disposition", "X-Request-ID"],
    )

    @application.get("/health", response_model=Status, tags=["Status"])
    def health():
        return {"status": "ok"}

    @application.get("/ready", response_model=Status, tags=["Status"],
                     responses={503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}})
    def ready(database: DatabaseDependency):
        with database.snapshot() as conn:
            missing = conn.execute("""SELECT count(*) AS total FROM unnest(%s::text[]) names(name)
                WHERE to_regclass(name) IS NULL OR NOT has_table_privilege(to_regclass(name), 'SELECT')
                """, (list(REQUIRED_RELATIONS),)).fetchone()["total"]
            if missing or conn.execute("SELECT version_num FROM public.alembic_version").fetchall() != [
                {"version_num": "0002"}
            ]:
                raise ApiError(503, "schema_not_ready", "The required database schema is unavailable.")
        return {"status": "ready"}

    application.include_router(router)
    return application


app = create_app()
