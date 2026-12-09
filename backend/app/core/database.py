from contextlib import contextmanager

from psycopg.rows import dict_row
from sqlalchemy import create_engine

from backend.app.exceptions.handlers import ApiError


class Database:
    def __init__(self, settings):
        self.engine = None
        if settings.database_url:
            self.engine = create_engine(
                settings.database_url.get_secret_value(),
                pool_size=settings.db_pool_size, max_overflow=settings.db_max_overflow,
                pool_timeout=settings.db_pool_timeout, pool_pre_ping=True,
                connect_args={
                    "options": f"-c timezone=UTC -c statement_timeout={settings.db_statement_timeout_ms}",
                    "connect_timeout": settings.db_connect_timeout, "prepare_threshold": None,
                },
            )

    @contextmanager
    def snapshot(self):
        if self.engine is None:
            raise ApiError(503, "database_unavailable", "Database is not configured.")
        pooled = self.engine.raw_connection()
        driver = pooled.driver_connection
        old_factory = driver.row_factory
        try:
            driver.row_factory = dict_row
            with driver.transaction():
                driver.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                yield driver
        finally:
            driver.row_factory = old_factory
            pooled.close()

    def dispose(self):
        if self.engine is not None:
            self.engine.dispose()
