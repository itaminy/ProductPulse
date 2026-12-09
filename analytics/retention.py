from decimal import Decimal

from analytics.cohorts import CohortSize
from analytics.core import Query


class RetentionCell(CohortSize):
    period: int
    period_unit: str
    mature: bool
    returned_users: int | None
    retention: Decimal | None


RETENTION = Query[RetentionCell]("retention", ("cohort_base",))
CLASSIC_DAYS = (1, 7, 14, 30, 60, 90)


def retention_parameters(matrix: str, segment: str, days=CLASSIC_DAYS):
    if matrix not in ("classic", "week", "month") or segment not in ("none", "channel", "country", "onboarding"):
        raise ValueError("Invalid retention matrix or cohort split.")
    if not days or any(not 1 <= value <= 3650 for value in days):
        raise ValueError("Retention days must be between 1 and 3650.")
    return {"matrix": matrix, "cohort_segment": segment, "retention_days": sorted(set(days)),
            "selected_period": None}
