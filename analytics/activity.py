from datetime import date
from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


class ActivityDay(TypedDict):
    day: date
    complete: bool
    wau_complete: bool
    mau_complete: bool
    dau: int | None
    wau: int | None
    mau: int | None
    dau_mau: Decimal | None
    wau_mau: Decimal | None
    new_users: int | None
    returning_users: int | None
    sessions: int | None
    mean_session_seconds: Decimal | None
    median_session_seconds: Decimal | None
    sessions_per_user: Decimal | None
    events_per_user: Decimal | None


ACTIVITY = Query[ActivityDay]("activity")
