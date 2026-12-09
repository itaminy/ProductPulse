from dataclasses import dataclass

from analytics.acquisition import ChannelResult, CohortLtv
from analytics.activity import ActivityDay
from analytics.churn import ChurnResult
from analytics.cohorts import CohortSize
from analytics.core import Query
from analytics.dashboards import FILTERED_SEGMENTS
from analytics.finance import CashMonth, CashResult, MrrPeriod, PlanMix, SubscriptionActivity
from analytics.funnels import FunnelStep
from analytics.reports import REPORTS, report_parameters
from analytics.retention import RetentionCell, retention_parameters
from analytics.segmentation import RfmGroup, RfmMember, SegmentMember

from backend.app.exceptions.handlers import ApiError
from backend.app.schemas import filters as f
from backend.app.schemas.responses import OverviewData, PageInfo, Report
from backend.app.services.overview import overview


COVERAGE = Query("coverage")


@dataclass(frozen=True)
class ReportSpec:
    name: str
    filters: type
    data_type: type
    units: dict[str, str]
    warnings: tuple[str, ...] = ()
    single: bool = False

    @property
    def schema(self):
        return Report[self.data_type, self.filters]


SPECS = {
    "overview": ReportSpec("overview", f.OverviewFilters, OverviewData,
                           {"activity": "users", "money": "currency", "retention": "ratio",
                            "paid_conversion": "ratio", "relative_change": "ratio"},
                           ("Same-length previous period; cohorts use a matched maturity cutoff.",)),
    "activity": ReportSpec("activity", f.Period, list[ActivityDay],
                           {"dau": "users", "wau": "users", "mau": "users", "duration": "seconds",
                            "stickiness": "ratio"}),
    "funnels": ReportSpec("funnel", f.FunnelFilters, list[FunnelStep],
                          {"users": "users", "transition": "seconds", "conversion": "ratio"},
                          ("Only mature entrants count; checkout attribution uses event timing.",)),
    "cohorts": ReportSpec("cohorts", f.CohortFilters, list[CohortSize], {"cohort_size": "users"}),
    "retention": ReportSpec("retention", f.RetentionFilters, list[RetentionCell], {"retention": "ratio"},
                            ("Onboarding groups are observational.",)),
    "churn": ReportSpec("churn", f.MoneyPeriod, ChurnResult, {"rates": "ratio", "mrr": "currency"},
                        ("Scheduled cancellations are unavailable; paid churn uses access state.",), True),
    "revenue": ReportSpec("cash", f.MoneyPeriod, CashResult, {"money": "currency", "rates": "ratio"},
                          ("Cash flows are not recognized accounting revenue; failure rate counts all currencies.",), True),
    "mrr": ReportSpec("mrr", f.MrrFilters, list[MrrPeriod], {"mrr": "currency/month", "arr": "currency/year"}),
    "cash-trend": ReportSpec("cash-trend", f.MoneyPeriod, list[CashMonth], {"money": "currency"}),
    "plan-mix": ReportSpec("plan-mix", f.PlanMixFilters, list[PlanMix], {"mrr": "currency/month"}),
    "subscription-activity": ReportSpec("subscription-activity", f.MoneyPeriod, list[SubscriptionActivity],
                                        {"events": "events", "users": "distinct users within row"}),
    "cohort-ltv": ReportSpec("cohort-ltv", f.CohortLtvFilters, list[CohortLtv], {"money": "currency", "coverage_day": "days"}),
    "acquisition": ReportSpec("channels", f.AcquisitionFilters, list[ChannelResult],
                              {"money": "currency", "rates": "ratio"},
                              ("LTV is observed over the chosen horizon; country-level spend is unavailable.",)),
    "segments": ReportSpec("segments", f.SegmentFilters, list[SegmentMember], {"recency": "days"}),
    "rfm": ReportSpec("rfm", f.RfmFilters, list[RfmMember],
                      {"recency": "days", "frequency": "charges", "monetary": "currency"}),
    "rfm-summary": ReportSpec("rfm-summary", f.RfmSummaryFilters, list[RfmGroup], {"monetary": "currency", "cash_share": "ratio"}),
}


def validate_categories(conn, filters):
    if filters.acquisition_channel is not None and conn.execute(
        "SELECT 1 FROM acquisition_channels WHERE code = %s", (filters.acquisition_channel,)
    ).fetchone() is None:
        raise ApiError(422, "unknown_channel", "Acquisition channel is not in the catalog.")
    currency = getattr(filters, "currency", None)
    if currency is not None and not conn.execute("""SELECT
        EXISTS (SELECT 1 FROM currencies WHERE code = %s) OR
        (%s = 'USD' AND NOT EXISTS (SELECT 1 FROM currencies)) AS supported""",
        (currency, currency),
    ).fetchone()["supported"]:
        raise ApiError(422, "unknown_currency", "Currency is not in the catalog.")
    plan = getattr(filters, "plan", None)
    if plan is not None and conn.execute("SELECT 1 FROM plans WHERE code = %s", (plan,)).fetchone() is None:
        raise ApiError(422, "unknown_plan", "Plan is not in the catalog.")


def report(conn, spec, filters):
    validate_categories(conn, filters)
    scope = filters.scope()
    warnings = list(spec.warnings)
    page = None
    if spec.name == "overview":
        data = overview(conn, filters)
        complete = data.current.complete
    else:
        query = REPORTS[spec.name]
        parameters = report_parameters(
            spec.name, funnel=getattr(filters, "funnel", "onboarding"),
            mode=getattr(filters, "mode", "strict"), window_hours=getattr(filters, "conversion_window", 168),
            matrix=getattr(filters, "matrix", "classic"), split=getattr(filters, "split", "none"),
        )
        if isinstance(filters, f.SegmentFilters) and filters.behavior is not None:
            query = FILTERED_SEGMENTS
            parameters["behavior"] = filters.behavior
        if isinstance(filters, (f.RfmFilters, f.RfmSummaryFilters)):
            parameters["rfm_segment"] = filters.rfm_segment
        if isinstance(filters, f.PlanMixFilters):
            parameters["plan"] = filters.plan
        if isinstance(filters, f.CohortLtvFilters):
            parameters.update(ltv_group=filters.group_by, maturity_floor=365 if filters.common_maturity else 0)
        if isinstance(filters, f.RetentionFilters) and filters.retention_period is not None:
            if filters.matrix == "classic":
                parameters = retention_parameters(filters.matrix, filters.split, [filters.retention_period])
            parameters["selected_period"] = filters.retention_period
        if isinstance(filters, f.Page):
            rows = query.page(conn, scope, limit=filters.limit + 1, offset=filters.offset, **parameters)
            page = PageInfo(limit=filters.limit, offset=filters.offset, has_more=len(rows) > filters.limit)
            rows = rows[:filters.limit]
        else:
            rows = query.run(conn, scope, **parameters)
        complete = COVERAGE.run(conn, scope)[0]["complete"]
        if spec.name == "funnel":
            complete = complete and rows[0]["censored_entrants"] == 0
        elif spec.name in ("cohorts", "retention"):
            key = "cohort_complete" if spec.name == "cohorts" else "mature"
            if any(not row[key] for row in rows):
                warnings.append("Some cohort cells on this page are incomplete.")
        elif spec.name == "channels":
            complete = complete and all(row["mature"] for row in rows)
        elif spec.name == "churn":
            complete = complete and rows[0]["behavior_complete"]
        data = rows[0] if spec.single else rows
    if not complete:
        warnings.append("The requested period or follow-up is incomplete; unavailable metrics are null.")
    return spec.schema(data=data, filters=filters.model_copy(update={"as_of_date": scope.as_of.date()}),
                       as_of=scope.as_of, currency=getattr(filters, "currency", None), complete=complete,
                       units=spec.units, warnings=warnings, pagination=page)
