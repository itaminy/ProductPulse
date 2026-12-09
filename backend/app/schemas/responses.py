from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field


Data = TypeVar("Data")
Filters = TypeVar("Filters", bound=BaseModel)


class Issue(BaseModel):
    field: str
    code: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str
    details: list[Issue] = Field(default_factory=list)


class PageInfo(BaseModel):
    limit: int
    offset: int
    has_more: bool


class Report(BaseModel, Generic[Data, Filters]):
    data: Data
    filters: Filters
    as_of: datetime
    currency: str | None
    complete: bool | None
    units: dict[str, str]
    warnings: list[str] = Field(default_factory=list)
    pagination: PageInfo | None = None


class Status(BaseModel):
    status: Literal["ok", "ready"]


class OverviewValues(BaseModel):
    users: int | None
    new_users: int | None
    dau: int | None
    wau: int | None
    mau: int | None
    stickiness: Decimal | None
    mrr: Decimal | None
    arr: Decimal | None
    active_paid_subscriptions: int | None
    paid_conversion: Decimal | None
    retention: Decimal | None
    net_cash: Decimal | None


class OverviewPeriod(BaseModel):
    start_date: date
    end_date: date
    cohort_end_date: date | None
    complete: bool
    metrics: OverviewValues


class OverviewData(BaseModel):
    current: OverviewPeriod
    previous: OverviewPeriod
    relative_change: dict[str, Decimal | None]
