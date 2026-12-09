from datetime import date
from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


class ChannelResult(TypedDict):
    channel: str
    currency: str
    horizon_days: int
    registrations: int
    registration_share: Decimal | None
    activation_d7: Decimal | None
    paid_conversion: Decimal | None
    retention_d7: Decimal | None
    retention_d30: Decimal | None
    mature: bool
    paid_users: int | None
    qualifying_payers: int | None
    marketing_spend: Decimal | None
    cost_per_registration: Decimal | None
    cac: Decimal | None
    observed_ltv: Decimal | None
    ltv_cac: Decimal | None
    gross_cash: Decimal | None
    net_cash: Decimal | None


CHANNELS = Query[ChannelResult]("acquisition")


class CohortLtv(TypedDict):
    month: date | None
    channel: str
    currency: str
    horizon_days: int
    registrations: int
    mature: bool
    net_cash: Decimal | None
    observed_ltv: Decimal | None
    marketing_spend: Decimal | None
    cac: Decimal | None
    coverage_day: int | None
    coverage_status: str


COHORT_LTV = Query[CohortLtv]("cohort_ltv")
