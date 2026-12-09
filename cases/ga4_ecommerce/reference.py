"""Small independent reference calculations for hand-worked test records."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def observed(value):
    if value is None or value.strip().lower() in {"", "<other>", "(not set)", "null"}:
        return None
    return value.strip()


def session(uid, values):
    ids = {value for value in values if value is not None}
    uid = observed(uid)
    if uid is not None and len(ids) == 1 and min(ids) > 0:
        return uid, min(ids)
    return None


def funnel(events, window_seconds=1800):
    """Return reached step count for one session with an eligible entry."""
    sequence = sorted((timestamp, name) for timestamp, name in events if timestamp is not None)
    entry = next((timestamp for timestamp, name in sequence if name == "view_item"), None)
    if entry is None:
        return 0
    previous = entry
    for reached, step in enumerate(("add_to_cart", "begin_checkout", "purchase"), start=1):
        following = next((ts for ts, name in sequence if name == step and previous < ts <= entry + window_seconds), None)
        if following is None:
            return reached
        previous = following
    return 4


def retention(first_days, active_days, cohort, horizon, end, weekly=False):
    enrollment_end = cohort + timedelta(days=6 if weekly else 0)
    users = [uid for uid, day in first_days.items() if cohort <= day <= enrollment_end]
    if enrollment_end + timedelta(days=horizon) > end:
        return len(users), None, None
    returned = sum(first_days[uid] + timedelta(days=horizon) in active_days.get(uid, ()) for uid in users)
    return len(users), returned, ratio(returned, len(users))


def orders(events):
    """Input rows contain transaction id, owner and an optional Decimal USD amount."""
    groups = defaultdict(list)
    for transaction, user, amount in events:
        if transaction := observed(transaction):
            groups[transaction].append((observed(user), amount))
    result = {}
    for transaction, rows in groups.items():
        users = {user for user, _ in rows if user is not None}
        amounts = {amount for _, amount in rows if amount is not None}
        if len(users) == 1:
            usd = min(amounts) if len(amounts) == 1 and min(amounts) >= 0 else None
            result[transaction] = (next(iter(users)), usd)
    return result


def money(orders_by_id):
    amounts = [usd for _, usd in orders_by_id.values() if usd is not None]
    total = sum(amounts, Decimal(0))
    return len(amounts), total if amounts or not orders_by_id else None, ratio(total, len(amounts))
