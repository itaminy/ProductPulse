from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from backend.app.schemas.filters import QualityFilters, RunFilters, RunStatus
from backend.app.schemas.responses import PageInfo


class Counts(BaseModel):
    read_count: int
    accepted: int
    rejected: int
    skipped: int
    loaded: int


class EtlRun(Counts):
    id: int
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    replay_of: int | None
    input_format: Literal["csv", "parquet"]
    timings_seconds: dict[str, float]
    has_error: bool


class RunsResponse(BaseModel):
    data: list[EtlRun]
    filters: RunFilters
    pagination: PageInfo
    last_successful_at: datetime | None


class TableQuality(Counts):
    table_name: str
    codes: dict[str, int]


class AffectedPeriod(BaseModel):
    grain: Literal["day", "week", "month"]
    period_start: date
    late_events: int


class QuarantineGroup(BaseModel):
    code: str
    records: int


class QualityData(BaseModel):
    run: EtlRun
    tables: list[TableQuality]
    errors_by_code: dict[str, int]
    quarantine: list[QuarantineGroup]
    affected_periods: list[AffectedPeriod]


class QualityResponse(BaseModel):
    data: QualityData | None
    filters: QualityFilters
    pagination: PageInfo
    last_successful_at: datetime | None


class ChannelOption(BaseModel):
    code: str
    name: str


class FilterOptions(BaseModel):
    countries: list[str]
    acquisition_channels: list[ChannelOption]
    currencies: list[str]
    grains: list[Literal["day", "week", "month"]]
    observed_from: date | None
    observed_through: date | None
