from datetime import date
from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


class MrrPeriod(TypedDict):
    period_start: date
    period_end_exclusive: date
    currency: str
    opening_mrr: Decimal
    new_mrr: Decimal
    expansion_mrr: Decimal
    contraction_mrr: Decimal
    churned_mrr: Decimal
    reactivation_mrr: Decimal
    closing_mrr: Decimal
    arr: Decimal
    reconciled: bool
    paid_subscriptions: int
    net_mrr_change: Decimal
    grr: Decimal | None
    nrr: Decimal | None


class CashResult(TypedDict):
    complete: bool
    currency: str
    gross_cash: Decimal | None
    refunds: Decimal | None
    net_cash: Decimal | None
    active_users: int | None
    paying_users: int | None
    arpu: Decimal | None
    arppu: Decimal | None
    refund_rate: Decimal | None
    failed_attempts_all_currencies: int | None
    successful_attempts_all_currencies: int | None
    payment_failure_rate: Decimal | None


class CashMonth(TypedDict):
    start_date: date
    end_date: date
    currency: str
    complete: bool
    gross_cash: Decimal | None
    refunds: Decimal | None
    net_cash: Decimal | None
    successful_attempts_all_currencies: int | None
    failed_attempts_all_currencies: int | None
    full_refunds: int | None
    partial_refunds: int | None


class PlanMix(TypedDict):
    plan_version_id: int
    plan: str
    plan_name: str
    billing_months: int
    currency: str
    paid_subscriptions: int
    mrr: Decimal


class SubscriptionActivity(TypedDict):
    month: date
    movement: str
    from_plan: str | None
    to_plan: str | None
    events: int
    users: int
    plan_detail: bool


MRR = Query[MrrPeriod]("mrr")
CASH = Query[CashResult]("cash", ("cash_period",))
CASH_TREND = Query[CashMonth]("cash_trend")
PLAN_MIX = Query[PlanMix]("plan_mix")
SUBSCRIPTION_ACTIVITY = Query[SubscriptionActivity]("subscription_activity")
