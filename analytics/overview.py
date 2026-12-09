from datetime import date
from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


class PopulationSnapshot(TypedDict):
    users: int
    paying: int
    mrr: Decimal
    arr: Decimal
    coverage_start: date | None
    observed: date
    complete: bool


POPULATION_SNAPSHOT = Query[PopulationSnapshot]("overview_population")
OVERVIEW_ACTIVITY = Query("overview_activity")
OVERVIEW_NET_CASH = Query("net_cash", ("cash_period",))
