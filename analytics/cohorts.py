from datetime import date
from typing import TypedDict

from analytics.core import Query


class CohortSize(TypedDict):
    cohort: date
    segment: str
    cohort_size: int
    cohort_complete: bool


COHORTS = Query[CohortSize]("cohorts", ("cohort_base",))
