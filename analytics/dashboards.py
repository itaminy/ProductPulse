from datetime import date
from decimal import Decimal
from typing import TypedDict

from analytics.churn import ChurnResult
from analytics.core import Query, sql_source
from analytics.retention import RETENTION
from analytics.segmentation import SegmentMember


class WeekdayActivity(TypedDict):
    weekday: int
    observed_days: int
    mean_dau: Decimal | None


class RetentionSummary(TypedDict):
    segment: str
    period: int
    eligible_cohorts: int
    cohort_size: int
    returned_users: int | None
    retention: Decimal | None


class ChurnPoint(ChurnResult):
    start_date: date
    end_date: date


class RetentionSummaryQuery(Query[RetentionSummary]):
    def source(self):
        return "WITH retention_cells AS (" + RETENTION.source() + ")\n" + sql_source(self.name)


class ChurnTrendQuery(Query[ChurnPoint]):
    def source(self):
        # The same churn calculation is evaluated for each reporting bucket. The
        # lateral CTE shadows only the reporting boundaries, not the source facts.
        return super().source() + "\n" + sql_source("churn") + "\n) result\nORDER BY p.start_day"


WEEKDAY_ACTIVITY = Query[WeekdayActivity]("activity_weekdays")
RETENTION_SUMMARY = RetentionSummaryQuery("retention_summary")
CHURN_TREND = ChurnTrendQuery("churn_trend")
FILTERED_SEGMENTS = Query[SegmentMember]("segments_filtered", ("segment_base",))
