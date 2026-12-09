from datetime import date
from typing import TypedDict

from analytics.core import Query


class LateImpact(TypedDict):
    event_day: date
    logged_late_events: int
    wau_through: date
    mau_through: date
    funnel_entrance_from: date
    funnel_entrance_through: date
    cohort_days: list[date]
    cohort_weeks: list[date]
    cohort_months: list[date]


LATE_IMPACT = Query[LateImpact]("late_impact")
