import csv
import json
from datetime import date, datetime
from decimal import Decimal

from analytics.acquisition import CHANNELS, COHORT_LTV
from analytics.activity import ACTIVITY
from analytics.churn import CHURN
from analytics.cohorts import COHORTS
from analytics.finance import CASH, CASH_TREND, MRR, PLAN_MIX, SUBSCRIPTION_ACTIVITY
from analytics.funnels import FUNNEL, funnel_parameters
from analytics.recalculation import LATE_IMPACT
from analytics.retention import RETENTION, retention_parameters
from analytics.segmentation import RFM, RFM_SUMMARY, SEGMENTS, SEGMENT_SUMMARY


REPORTS = {
    "activity": ACTIVITY, "funnel": FUNNEL, "cohorts": COHORTS, "retention": RETENTION, "churn": CHURN,
    "cash": CASH, "mrr": MRR, "channels": CHANNELS, "unit-economics": CHANNELS,
    "cash-trend": CASH_TREND, "plan-mix": PLAN_MIX, "subscription-activity": SUBSCRIPTION_ACTIVITY,
    "cohort-ltv": COHORT_LTV,
    "segments": SEGMENTS, "segment-summary": SEGMENT_SUMMARY, "rfm": RFM, "rfm-summary": RFM_SUMMARY,
    "late-impact": LATE_IMPACT,
}


def report_parameters(name, *, funnel="onboarding", mode="strict", window_hours=168,
                      matrix="classic", split="none", run_id=None):
    if name == "funnel":
        return funnel_parameters(funnel, mode, window_hours)
    if name in ("retention", "cohorts"):
        return retention_parameters(matrix, split)
    if name in ("channels", "unit-economics"):
        return {"pooled": name == "unit-economics"}
    if name in ("rfm", "rfm-summary"):
        return {"rfm_segment": None}
    if name == "cohort-ltv":
        return {"ltv_group": "channel", "maturity_floor": 0}
    if name == "plan-mix":
        return {"plan": None}
    if name == "late-impact":
        if not 1 <= window_hours <= 87600 or (run_id is not None and run_id < 1):
            raise ValueError("Invalid window or ETL run ID.")
        return {"window_hours": window_hours, "run_id": run_id}
    return {}


def encode(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Cannot export {type(value).__name__}.")


def export(rows, stream, output_format):
    if output_format == "json":
        json.dump(rows, stream, default=encode, ensure_ascii=False, indent=2)
        stream.write("\n")
    elif rows:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: (json.dumps(value, default=encode, ensure_ascii=False) if isinstance(value, list)
                      else encode(value) if isinstance(value, (Decimal, date)) else value)
                for key, value in row.items()
            })
