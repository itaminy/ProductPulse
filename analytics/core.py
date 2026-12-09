from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Generic, Literal, TypeVar, cast

import psycopg
from psycopg.rows import dict_row
from sqlalchemy import make_url


Grain = Literal["day", "week", "month"]
Row = TypeVar("Row")
DAY = timedelta(days=1)
SQL_DIR = Path(__file__).with_name("sql")


@dataclass(frozen=True)
class Scope:
    start: date
    end: date
    as_of: datetime | None = None
    observed_through: date | None = None
    channel: str | None = None
    country: str | None = None
    currency: str = "USD"
    grain: Grain = "month"
    horizon: int = 90
    observed_from: date | None = None

    def __post_init__(self):
        if self.start > self.end or self.end == date.max or self.observed_through == date.max:
            raise ValueError("Invalid inclusive date range.")
        if self.observed_from and self.observed_through and self.observed_from > self.observed_through:
            raise ValueError("Invalid observation range.")
        if self.as_of is not None and self.as_of.utcoffset() is None:
            raise ValueError("as_of requires an explicit timezone.")
        if self.grain not in ("day", "week", "month") or not 1 <= self.horizon <= 3650:
            raise ValueError("Unsupported grain or horizon outside 1–3650 days.")
        for name, value, length in (("country", self.country, 2), ("currency", self.currency, 3)):
            if value is not None and (len(value) != length or not value.isascii() or
                                      not value.isalpha() or not value.isupper()):
                raise ValueError(f"{name} must be an uppercase ISO-style code.")

    def parameters(self):
        stop = self.end + DAY
        return {
            "start": self.start, "stop": stop, "as_of": (
                self.as_of or datetime.combine(stop, time.min, timezone.utc)
            ), "observed_stop": self.observed_through + DAY if self.observed_through else None,
            "channel": self.channel, "country": self.country, "currency": self.currency,
            "grain": self.grain, "horizon": self.horizon,
            "observed_from": self.observed_from,
        }


@lru_cache(maxsize=None)
def sql_source(name):
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Query(Generic[Row]):
    name: str
    prelude: tuple[str, ...] = ()

    def source(self):
        return "\n".join(sql_source(name) for name in ("scope", *self.prelude, self.name))

    def run(self, connection, scope: Scope, **parameters) -> list[Row]:
        rows = connection.execute(
            self.source(), scope.parameters() | parameters
        ).fetchall()
        return cast(list[Row], rows)

    def page(self, connection, scope: Scope, *, limit: int, offset: int, **parameters) -> list[Row]:
        if limit < 1 or offset < 0:
            raise ValueError("Invalid SQL page.")
        rows = connection.execute(
            self.source() + "\nLIMIT %(page_limit)s OFFSET %(page_offset)s",
            scope.parameters() | parameters | {"page_limit": limit, "page_offset": offset},
        ).fetchall()
        return cast(list[Row], rows)

    def explain(self, connection, scope: Scope, **parameters) -> dict:
        row = connection.execute(
            "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + self.source(),
            scope.parameters() | parameters,
        ).fetchone()
        return row["QUERY PLAN"][0]


class Analytics:
    def __init__(self, database_url):
        url = make_url(database_url)
        if url.drivername != "postgresql+psycopg":
            raise ValueError("Analytics requires a postgresql+psycopg URL.")
        self._dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)

    @contextmanager
    def snapshot(self):
        with psycopg.connect(self._dsn, row_factory=dict_row, options="-c timezone=UTC",
                             prepare_threshold=None) as connection:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield connection
