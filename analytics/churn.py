from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


class ChurnResult(TypedDict):
    complete: bool
    behavior_complete: bool
    inactivity_days: int
    user_base: int | None
    churned_users: int | None
    user_churn_rate: Decimal | None
    reactivated_users: int | None
    paid_base: int | None
    churned_subscribers: int | None
    subscription_churn_rate: Decimal | None
    cancelled_subscriptions: int | None
    paid_access_ends: int | None
    reactivated_subscribers: int | None
    scheduled_cancellations: int | None
    currency: str
    opening_mrr: Decimal | None
    lost_base_mrr: Decimal | None
    revenue_churn_rate: Decimal | None


CHURN = Query[ChurnResult]("churn")
