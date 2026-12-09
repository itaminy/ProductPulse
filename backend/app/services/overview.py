from dataclasses import replace
from decimal import Decimal

from analytics.acquisition import CHANNELS
from analytics.overview import OVERVIEW_ACTIVITY, OVERVIEW_NET_CASH, POPULATION_SNAPSHOT

from backend.app.schemas.filters import DAY
from backend.app.schemas.responses import OverviewData, OverviewPeriod, OverviewValues


def overview(conn, filters):
    current = filters.scope()
    duration = current.end - current.start + DAY
    previous = replace(current, start=current.start - duration, end=current.start - DAY)
    snapshot = POPULATION_SNAPSHOT.run(conn, current)[0]
    coverage_start = snapshot["coverage_start"]
    observed_stop = snapshot["observed"]
    min_horizon = max(filters.horizon, filters.retention_period)
    cohort_cut = observed_stop - min_horizon * DAY - DAY
    trailing = max(0, (current.end - cohort_cut).days)

    def period(scope, population):
        available_close = ((coverage_start is None or scope.end >= coverage_start)
                           and scope.end < observed_stop)
        complete = population["complete"]
        day = OVERVIEW_ACTIVITY.run(conn, scope)[0] if available_close else {}
        cash = OVERVIEW_NET_CASH.run(conn, scope)[0]["net_cash"] if complete else None
        end = scope.end - trailing * DAY
        cohort = None
        if (end >= scope.start and end < observed_stop and
                (coverage_start is None or scope.start >= coverage_start)):
            cohort = CHANNELS.run(conn, replace(scope, end=end), pooled=True)[0]
        return OverviewPeriod(
            start_date=scope.start, end_date=scope.end, complete=complete,
            cohort_end_date=end if cohort is not None else None,
            metrics=OverviewValues(
                users=population["users"] if available_close else None,
                active_paid_subscriptions=population["paying"] if available_close else None,
                new_users=day.get("new_users"),
                dau=day.get("dau"), wau=day.get("wau"), mau=day.get("mau"),
                stickiness=day.get("dau_mau"),
                mrr=population["mrr"] if available_close else None,
                arr=population["arr"] if available_close else None,
                paid_conversion=cohort["paid_conversion"] if cohort is not None else None,
                retention=cohort[f"retention_d{filters.retention_period}"] if cohort is not None else None,
                net_cash=cash,
            ),
        )

    now = period(current, snapshot)
    before = period(previous, POPULATION_SNAPSHOT.run(conn, previous)[0])
    comparable = now.complete and before.complete
    changes = {}
    for key, value in now.metrics:
        reference = getattr(before.metrics, key)
        changes[key] = ((Decimal(value) - Decimal(reference)) / abs(reference)
                        if comparable and value is not None and reference not in (None, 0) else None)
    return OverviewData(current=now, previous=before, relative_change=changes)
