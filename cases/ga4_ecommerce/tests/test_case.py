from datetime import date
from decimal import Decimal

import pytest

from cases.ga4_ecommerce.analysis import REPORTS, calendar, load_run, reconcile, render
from cases.ga4_ecommerce.reference import funnel, money, orders, ratio, retention, session


def test_session_uses_user_and_unique_positive_parameter():
    assert session("A", [None, 42, 42]) == ("A", 42)
    assert session("B", [42]) != session("A", [42])
    for user, values in ((None, [42]), ("<Other>", [42]), ("A", [42, 43]), ("A", [0]), ("A", [])):
        assert session(user, values) is None


@pytest.mark.parametrize(("events", "count"), [
    ([(0, "view_item"), (10, "add_to_cart"), (12, "begin_checkout"), (1800, "purchase")], 4),
    ([(0, "view_item"), (0, "add_to_cart"), (12, "begin_checkout"), (15, "purchase")], 1),
    ([(0, "view_item"), (10, "add_to_cart"), (9, "begin_checkout"), (14, "purchase")], 2),
    ([(0, "view_item"), (10, "add_to_cart"), (12, "begin_checkout"), (1801, "purchase")], 3),
    ([(None, "view_item"), (10, "purchase")], 0),
])
def test_funnel_requires_strict_order_and_bounded_window(events, count):
    assert funnel(events) == count


def test_purchase_replays_and_conflicts_preserve_money_coverage():
    covered = orders([
        ("order-1", "A", None), ("order-1", "A", Decimal("40.10")), ("order-1", None, Decimal("40.10")),
        ("order-2", "B", None), ("order-3", "C", Decimal("10")), ("order-3", "D", Decimal("10")),
        ("order-4", "A", Decimal("-1")), ("order-4", "A", Decimal("16")), (None, "A", Decimal("200")),
    ])
    assert covered == {"order-1": ("A", Decimal("40.10")), "order-2": ("B", None), "order-4": ("A", None)}
    assert money(covered) == (1, Decimal("40.10"), Decimal("40.10"))
    assert money({}) == (0, Decimal("0"), None)
    assert money({"unknown": ("B", None)}) == (0, None, None)
    assert ratio(0, 0) is None


def test_retention_distinguishes_zero_from_censoring_and_respects_end_boundary():
    start, middle, end = date(2021, 1, 4), date(2021, 1, 5), date(2021, 1, 11)
    first = {"A": start, "B": start, "C": middle}
    activity = {"A": {start, end}, "B": {start}, "C": {middle}}
    assert retention(first, activity, start, 7, end) == (2, 1, 0.5)
    assert retention(first, activity, start, 1, end) == (2, 0, 0.0)
    assert retention(first, activity, start, 14, end) == (2, None, None)
    assert retention(first, activity, start, 7, end, weekly=True) == (3, None, None)
    assert retention({}, {}, start, 1, end) == (0, 0, None)


def test_render_and_missing_exports(tmp_path):
    assert len(calendar()) == 92
    for report in REPORTS:
        sql = render(report)
        assert sql.endswith(";\n")
        if report != "inventory":
            assert "_TABLE_SUFFIX BETWEEN '20201101' AND '20210131'" in sql
    with pytest.raises(ValueError, match="Unknown report"):
        render("../secrets")
    with pytest.raises(FileNotFoundError, match="inventory.csv"):
        load_run(tmp_path)
    with pytest.raises(ValueError, match="Missing source tables"):
        reconcile({"inventory": []})


def test_separately_exported_counts_and_money_reconcile():
    days = calendar()
    activity = [{"day": str(day), "events": "0", "first_observed_users": "0"} for day in days]
    activity[0].update(events="4", first_observed_users="1")
    day_revenue = [{"grain": "day", "day": str(day), "orders": "0", "priced_orders": "0"} for day in days]
    day_revenue[0].update(orders="1", priced_orders="1")
    window = {"grain": "window", "orders": "1", "priced_orders": "1", "revenue_usd": "40.10", "aov_usd": "40.10"}
    stages = ("view_item", "add_to_cart", "begin_checkout", "purchase")
    exports = {
        "inventory": [{"table_name": f"events_{day:%Y%m%d}"} for day in days],
        "quality": [{"first_day": str(days[0]), "last_day": str(days[-1]), "observed_days": "92",
                     "date_mismatches": "0", "events": "4", "users": "1"}],
        "activity": activity,
        "distribution": [{"dimension": "event", "label": stage, "events": "1"} for stage in stages],
        "funnel": [{"dimension": "all", "stage": stage, "stage_order": str(index), "sessions": "1"}
                   for index, stage in enumerate(stages, start=1)],
        "retention": [{"mature": "true", "cohort_users": "2", "retained": "1", "retention": "0.5"},
                      {"mature": "false", "cohort_users": "1", "retained": "", "retention": ""}],
        "revenue": day_revenue + [window],
        "order_values": [{"amount_usd": "40.10", "orders": "1"}],
    }
    assert reconcile(exports)["revenue"] == window
    exports["retention"][1]["retention"] = "0"
    with pytest.raises(ValueError, match="Immature cohort"):
        reconcile(exports)
    exports["retention"][1]["retention"] = ""
    exports["order_values"][0]["amount_usd"] = "40.00"
    with pytest.raises(ValueError, match="revenue does not reconcile"):
        reconcile(exports)
