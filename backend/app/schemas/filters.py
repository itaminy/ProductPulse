from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from analytics.core import Scope


MAX_DAYS = 731
DAY = timedelta(days=1)
Grain = Literal["day", "week", "month"]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
RunStatus = Literal["running", "succeeded", "failed", "interrupted", "replayed"]


class StrictQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Population(StrictQuery):
    end_date: date = Field(description="Last UTC day, inclusive.")
    as_of_date: date | None = Field(default=None, description="Visibility cutoff at 00:00 UTC.")
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    acquisition_channel: str | None = Field(default=None, max_length=64, pattern=r"^[a-z0-9_]+$")

    @model_validator(mode="after")
    def check_dates(self):
        if not date(1900, 1, 1) <= self.end_date <= date(9998, 12, 31):
            raise ValueError("end_date is outside the supported range.")
        if self.as_of_date and self.as_of_date < date(1900, 1, 1):
            raise ValueError("as_of_date is outside the supported range.")
        return self

    def scope(self):
        return Scope(
            start=getattr(self, "start_date", self.end_date), end=self.end_date,
            as_of=datetime.combine(self.as_of_date or (self.end_date + DAY), time.min, timezone.utc),
            channel=self.acquisition_channel, country=self.country,
            currency=getattr(self, "currency", "USD"), grain=getattr(self, "grain", None) or "month",
            horizon=getattr(self, "horizon", 90),
        )


class Period(Population):
    start_date: date = Field(description="First UTC day, inclusive.")

    @model_validator(mode="after")
    def check_period(self):
        if self.start_date < date(1900, 1, 1) or not 0 <= (self.end_date - self.start_date).days < MAX_DAYS:
            raise ValueError(f"Select an ordered range of at most {MAX_DAYS} days.")
        return self


class MoneyPeriod(Period):
    currency: Currency = "USD"


class MrrFilters(MoneyPeriod):
    grain: Grain = "month"


class FunnelFilters(Period):
    funnel: Literal["onboarding", "tasks", "checkout", "activation"] = "onboarding"
    mode: Literal["strict", "independent"] = "strict"
    conversion_window: int = Field(168, ge=1, le=2160, description="Hours from first entrance.")


class Page(StrictQuery):
    limit: int = Field(100, ge=1, le=1000)
    offset: int = Field(0, ge=0, le=1_000_000)


class CohortFilters(Period, Page):
    grain: Grain = "month"
    split: Literal["none", "channel", "country", "onboarding"] = "none"


class RetentionFilters(CohortFilters):
    grain: Grain | None = None
    matrix: Literal["classic", "week", "month"] = "classic"
    retention_period: int | None = Field(default=None, ge=0, le=365, description="One offset in matrix units.")

    @model_validator(mode="after")
    def check_matrix(self):
        if self.matrix != "classic" and self.grain is not None:
            raise ValueError("grain applies to classic retention only. Matrix sets the cohort grain.")
        bounds = {"classic": (1, 365), "week": (0, 12), "month": (0, 6)}
        lo, hi = bounds[self.matrix]
        if self.retention_period is not None and not lo <= self.retention_period <= hi:
            raise ValueError("retention_period is outside the selected matrix.")
        return self


class AcquisitionFilters(MoneyPeriod):
    horizon: int = Field(90, ge=1, le=365, description="Observation horizon in days for LTV, payment conversion and CAC.")


class OverviewFilters(MoneyPeriod):
    horizon: int = Field(30, ge=1, le=365, description="Payment conversion horizon in days.")
    retention_period: Annotated[Literal[7, 30], BeforeValidator(int)] = 7


class SegmentFilters(Population, Page):
    behavior: Literal["New Users", "Active Users", "Power Users", "At Risk", "Dormant Users", "Churned Users"] | None = None


class RetentionSummaryFilters(Period):
    grain: Grain = "month"
    split: Literal["none", "channel", "onboarding"] = "none"


class ChurnTrendFilters(MoneyPeriod):
    grain: Literal["week", "month"] = "month"


class RfmFilters(Population, Page):
    currency: Currency = "USD"
    rfm_segment: Literal["Champions", "Loyal Customers", "Potential Loyalists", "New Customers", "At Risk", "Lost Customers"] | None = None


class RfmSummaryFilters(Population):
    currency: Currency = "USD"
    rfm_segment: Literal["Champions", "Loyal Customers", "Potential Loyalists", "New Customers", "At Risk", "Lost Customers"] | None = None


class PlanMixFilters(MoneyPeriod):
    plan: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,64}$")


class CohortLtvFilters(AcquisitionFilters):
    group_by: Literal["channel", "month", "monthly_channel"] = "channel"
    common_maturity: bool = False


class QualityFilters(Page):
    run_id: int | None = Field(default=None, ge=1, le=2**63 - 1)


class RunFilters(Page):
    status: RunStatus | None = None
