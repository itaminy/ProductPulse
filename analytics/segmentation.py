from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


class SegmentMember(TypedDict):
    user_id: int
    behavior: str
    paying: bool
    age_days: int
    days_since_activity: int | None
    active_days_30: int
    inactive_next_30: bool | None


class SegmentSummary(TypedDict):
    behavior: str
    users: int
    share: Decimal
    paying_users: int
    followup_users: int
    no_activity_next_30: int | None
    no_activity_rate_30: Decimal | None


class RfmMember(TypedDict):
    user_id: int
    currency: str
    recency_days: int
    frequency: int
    monetary: Decimal
    r_score: int
    f_score: int
    m_score: int
    segment: str


class RfmGroup(TypedDict):
    segment: str | None
    r_score: int | None
    f_score: int | None
    m_score: int | None
    users: int
    monetary: Decimal
    cash_share: Decimal | None
    grain: str
    average_frequency: Decimal
    average_monetary: Decimal


SEGMENTS = Query[SegmentMember]("segments", ("segment_base",))
SEGMENT_SUMMARY = Query[SegmentSummary]("segment_summary", ("segment_base",))
RFM = Query[RfmMember]("rfm_members", ("rfm",))
RFM_SUMMARY = Query[RfmGroup]("rfm_summary", ("rfm",))
