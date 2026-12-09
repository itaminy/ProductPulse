import calendar
import json
from collections import Counter
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from math import cos, exp, pi, sin
from uuid import NAMESPACE_URL, uuid5

import numpy as np

from synthetic.config import (
    CHANNELS, COUNTRIES, DAY, EVENT_TYPES, EXPERIMENTS, FOLLOWUP_EXPERIMENTS,
    NEW_PRICES, PRICES, PRODUCT_ACTIONS,
)


SECOND = timedelta(seconds=1)
CENT = Decimal("0.01")


def month_due(when, anchor):
    year = when.year + (when.month == 12)
    month = when.month % 12 + 1
    return when.replace(year=year, month=month, day=min(anchor, calendar.monthrange(year, month)[1]))


class Simulation:
    def __init__(self, config, emit):
        self.config = config
        self.emit = emit
        self.rng = np.random.default_rng(config.seed)
        self.namespace = uuid5(NAMESPACE_URL, f"productpulse:synthetic:{config.seed}")
        self.ids = Counter()
        self.stats = Counter()
        self.channels = Counter(dict.fromkeys((channel.code for channel in CHANNELS), 0))
        self.plans = Counter(dict.fromkeys(PRICES, 0))
        self.countries = Counter()
        self.attempts = Counter()
        self.active_days = Counter()
        self.charges = Decimal(0)
        self.refunds = Decimal(0)
        self.mrr = Decimal(0)
        self.span = config.stop - config.first
        self.price_change = config.first + self.span // 2
        self.disruption_start = config.first + self.span * .63
        self.disruption_end = min(config.stop, self.disruption_start + 12 * DAY)
        followups = FOLLOWUP_EXPERIMENTS[:{"small": 0, "medium": 4, "full": 8}[config.size]]
        self.followups = {}
        for surface, code, *_ in followups:
            self.followups.setdefault(surface, []).append(code)
        self.experiments = {
            code: (index, config.first + self.span * start, config.first + self.span * end, effect)
            for index, (code, start, end, effect) in enumerate(
                (*EXPERIMENTS, *(record[1:] for record in followups)), 1
            )
        }
        days = (config.stop - config.first).days
        weights = []
        for index in range(days):
            day = config.start + index * DAY
            week = .68 if day.weekday() >= 5 else 1.0
            year = 1 + .24 * sin(2 * pi * (day.timetuple().tm_yday - 22) / 365.25)
            weights.append(week * year * exp(1.35 * index / days))
        self.registration_weights = np.asarray(weights) / sum(weights)
        weights = 1 / (1 + np.arange(len(COUNTRIES)) * .23)
        self.market_weights = weights / weights.sum()
        self.channel_weights = np.array([channel.weight for channel in CHANNELS])
        self.price_versions = {}

    def next_id(self, name):
        self.ids[name] += 1
        return self.ids[name]

    def external_id(self, name, index):
        return str(uuid5(self.namespace, f"{name}:{index}"))

    def chance(self, probability):
        return self.rng.random() < min(1, max(0, probability))

    def recorded(self, when):
        return min(self.config.stop - timedelta(microseconds=1), when + SECOND)

    def active_experiment(self, code, when):
        _, start, end, _ = self.experiments[code]
        return start <= when < end

    def disrupts(self, when):
        return self.disruption_start <= when < self.disruption_end

    def catalogs(self):
        self.emit("currencies", {"code": "USD"})
        for index, channel in enumerate(CHANNELS, 1):
            self.emit("acquisition_channels", {"id": index, "code": channel.code, "name": channel.name})
        for code, active in EVENT_TYPES.items():
            self.emit("event_types", {"code": code, "counts_as_activity": active})
        for index, (code, price) in enumerate(PRICES.items(), 1):
            self.emit("plans", {"id": index, "code": code})
            versions = [(self.config.first, price)]
            if code in NEW_PRICES:
                versions.append((self.price_change, NEW_PRICES[code]))
            for when, amount in versions:
                version_id = self.next_id("plan_versions")
                self.price_versions.setdefault(code, []).append((when, version_id, Decimal(amount)))
                self.emit("plan_versions", {
                    "id": version_id, "plan_id": index, "name": code.title(), "currency": "USD",
                    "billing_months": 1, "price": Decimal(amount), "effective_at": when,
                    "recorded_at": when,
                })
        for code, (index, start, end, _) in self.experiments.items():
            self.emit("experiments", {
                "id": index, "code": code, "started_at": start, "ended_at": end,
                "recorded_at": start,
            })
            for variant in ("control", "treatment"):
                self.emit("experiment_variants", {
                    "experiment_id": index, "code": variant, "is_control": variant == "control",
                })

    def prospect(self, user_id):
        while True:
            attempt = self.next_id("prospects")
            day = int(self.rng.choice(len(self.registration_weights), p=self.registration_weights))
            when = self.config.first + day * DAY + int(self.rng.integers(0, 86400)) * SECOND
            country = int(self.rng.choice(len(COUNTRIES), p=self.market_weights))
            weights = self.channel_weights * (1 + .24 * np.cos(np.arange(len(CHANNELS)) + country))
            channel_index = int(self.rng.choice(len(CHANNELS), p=weights / weights.sum()))
            channel = CHANNELS[channel_index]
            self.attempts[channel_index + 1, when.date()] += 1
            code = "signup_simplification"
            variant = None
            effect = 0
            if self.active_experiment(code, when):
                variant = "treatment" if self.chance(.5) else "control"
                if variant == "treatment":
                    effect = self.experiments[code][3]
            accepted = self.chance(channel.signup + .065 * cos(country) + effect)
            if variant:
                self.emit("signup_attempts", {
                    "attempt_id": self.external_id("prospects", attempt), "occurred_at": when,
                    "experiment_code": code, "variant_code": variant, "completed": bool(accepted),
                    "user_id": user_id if accepted else None,
                })
            if accepted:
                return when, channel_index, country, variant

    def spend(self):
        for (channel_id, day), attempts in sorted(self.attempts.items()):
            channel = CHANNELS[channel_id - 1]
            multiplier = Decimal(int(self.rng.integers(80, 130))) / Decimal(100)
            amount = (attempts * channel.cost * multiplier).quantize(CENT)
            midnight = self.config.first + (day - self.config.start)
            self.emit("marketing_spend", {
                "id": self.next_id("marketing_spend"), "acquisition_channel_id": channel_id,
                "source": "synthetic_campaigns", "external_id": f"{channel.code}:{day}",
                "spend_date": day, "currency": "USD", "amount": amount,
                "recorded_at": min(self.config.stop - SECOND, midnight + DAY - SECOND),
            })

    def run(self, progress):
        self.catalogs()
        for user_id in range(1, self.config.users + 1):
            UserHistory(self, user_id, *self.prospect(user_id)).run()
            if progress and (user_id == self.config.users or user_id % max(1, self.config.users // 20) == 0):
                progress(user_id, self.config.users)
        self.spend()
        last = self.config.end
        return {
            "users_by_channel": dict(self.channels), "users_by_final_plan": dict(self.plans),
            "countries_observed": len(self.countries), "activity": {
                "last_day_dau": self.active_days[last], "last_day_wau": self.stats["last_wau"],
                "last_day_mau": self.stats["last_mau"], "mean_daily_dau": round(
                    sum(self.active_days.values()) / self.span.days, 2
                ),
            },
            "lifecycle": dict(sorted(self.stats.items())),
            "paid_conversion_pct": round(100 * self.stats["ever_paid"] / self.config.users, 2),
            "money_usd": {"charges": str(self.charges), "refunds": str(self.refunds),
                          "net": str(self.charges - self.refunds), "ending_mrr": str(self.mrr)},
        }

    def truth(self):
        return {
            "experiment_probability_changes": {
                code: {"effect": effect, "starts_at": start.isoformat(), "ends_at": end.isoformat()}
                for code, (_, start, end, effect) in self.experiments.items()
            },
            "attribution_assumptions": [asdict(channel) | {"cost": str(channel.cost)} for channel in CHANNELS],
            "country_codes": list(COUNTRIES),
            "price_change_at": self.price_change.isoformat(),
            "disruption": {"from": self.disruption_start.isoformat(),
                           "until": self.disruption_end.isoformat()},
        }


class UserHistory:
    def __init__(self, simulation, user_id, registered, channel_index, market, signup_variant):
        self.sim = simulation
        self.user_id = user_id
        self.registered = registered
        self.channel_index = channel_index
        self.channel = CHANNELS[channel_index]
        self.market = market
        self.signup_variant = signup_variant
        self.variants = {}
        self.activity = set()
        self.onboarded = False
        self.project = False
        self.plan = "free"
        self.version = None
        self.due = None
        self.anchor = None
        self.ever_paid = False
        self.inactive_until = registered
        self.engagement = float(simulation.rng.lognormal(-.12, .60)) * self.channel.activity
        self.engagement *= 1 + .18 * sin(market)

    def assignment(self, code, when, variant=None):
        if not self.sim.active_experiment(code, when):
            return 0
        experiment_id, _, _, effect = self.sim.experiments[code]
        if code not in self.variants:
            if variant is None:
                variant = "treatment" if self.sim.chance(.5) else "control"
            self.variants[code] = variant
            self.sim.emit("experiment_assignments", {
                "experiment_id": experiment_id, "user_id": self.user_id, "variant_code": variant,
                "assigned_at": when, "recorded_at": self.sim.recorded(when),
            })
        return effect if self.variants[code] == "treatment" else 0

    def event(self, code, when, session_id=None, properties=None):
        index = self.sim.next_id("events")
        self.sim.emit("events", {
            "id": index, "external_id": self.sim.external_id("events", index), "user_id": self.user_id,
            "session_id": session_id, "event_type": code, "occurred_at": when,
            "recorded_at": self.sim.recorded(when),
            "properties": json.dumps(properties or {}, sort_keys=True, separators=(",", ":")),
        })
        if EVENT_TYPES[code]:
            self.activity.add(when.date())

    def surface_effect(self, code, when):
        return self.assignment(code, when) + sum(
            self.assignment(followup, when) for followup in self.sim.followups.get(code, ())
        )

    def change_plan(self, plan, when, status="active"):
        index = self.sim.next_id("subscription_events")
        self.plan = plan
        self.version = None
        if status == "active":
            self.version = next(version for version in reversed(self.sim.price_versions[plan])
                                if version[0] <= when)
        self.sim.emit("subscription_events", {
            "id": index, "external_id": self.sim.external_id("subscription_events", index),
            "subscription_id": self.user_id, "plan_version_id": self.version[1] if self.version else None,
            "effective_at": when, "source_sequence": index, "status": status,
            "recorded_at": self.sim.recorded(when),
        })

    def payment(self, amount, when, refund_of=None):
        index = self.sim.next_id("payments")
        self.sim.emit("payments", {
            "id": index, "subscription_id": self.user_id, "provider": "synthetic_billing",
            "external_id": f"payment-{index}", "currency": "USD", "amount": amount,
            "kind": "refund" if refund_of is not None else "charge", "refund_of_id": refund_of,
            "occurred_at": when, "recorded_at": self.sim.recorded(when),
        })
        return index

    def charge(self, when):
        sim = self.sim
        amount = self.version[2]
        payment = self.payment(amount, when)
        sim.charges += amount
        sim.stats["successful_charges"] += 1
        if sim.chance(.042):
            refund_at = when + int(sim.rng.integers(1, 19)) * DAY
            if refund_at < sim.config.stop:
                fraction = Decimal(1) if sim.chance(.37) else Decimal("0.35")
                refunded = (amount * fraction).quantize(CENT)
                self.payment(refunded, refund_at, refund_of=payment)
                sim.refunds += refunded
                sim.stats["full_refunds" if refunded == amount else "partial_refunds"] += 1

    def process_billing(self, before):
        sim = self.sim
        while self.due is not None and self.due < before:
            when = self.due
            days_inactive = (when.date() - max(self.activity, default=self.registered.date())).days
            cancelled = sim.chance(.075 + .14 * (days_inactive > 28))
            failed = False
            if not cancelled and sim.chance(.075):
                self.event("payment_failed", when, properties={"stage": "renewal"})
                sim.stats["failed_payments"] += 1
                failed = not sim.chance(.36)
            if cancelled or failed:
                self.change_plan("free", when, status="ended")
                self.due = None
                self.inactive_until = when + 18 * DAY
                sim.stats["paid_exits"] += 1
            else:
                if sim.chance(.12):
                    other = [plan for plan in PRICES if plan not in ("free", self.plan)]
                    self.change_plan(str(sim.rng.choice(other, p=[.73, .27])), when)
                    sim.stats["paid_plan_changes"] += 1
                self.charge(when)
                self.due = month_due(when, self.anchor)
                sim.stats["renewals"] += 1

    def checkout(self, when, end, session_id):
        sim = self.sim
        step = (end - when) // 3
        if not step or not self.project or self.due is not None or when < self.inactive_until:
            return
        if not sim.chance(.18 * self.channel.checkout):
            return
        self.event("pricing_viewed", when, session_id)
        pricing_effect = self.surface_effect("pricing_page", when)
        if not sim.chance(.34 + pricing_effect + .045 * cos(self.market)):
            return
        when += step
        self.event("checkout_started", when, session_id)
        checkout_effect = self.surface_effect("checkout_redesign", when)
        when += step
        disruption = .23 if sim.disrupts(when) else 0
        if not sim.chance(.83 + checkout_effect - disruption):
            self.event("payment_failed", when, session_id, {"stage": "checkout"})
            sim.stats["failed_payments"] += 1
            return
        plan = str(sim.rng.choice(("basic", "pro", "business"), p=[.61, .31, .08]))
        self.change_plan(plan, when)
        self.anchor = when.day
        self.due = month_due(when, self.anchor)
        self.charge(when)
        sim.stats["reactivations" if self.ever_paid else "ever_paid"] += 1
        self.ever_paid = True

    def visit(self, when, initial=False):
        sim = self.sim
        self.process_billing(when + timedelta(microseconds=1))
        session_id = sim.next_id("sessions")
        end = min(sim.config.stop - timedelta(microseconds=1),
                  when + int(sim.rng.integers(4, 48)) * timedelta(minutes=1))
        sim.emit("sessions", {
            "id": session_id, "external_id": sim.external_id("sessions", session_id),
            "user_id": self.user_id, "started_at": when, "ended_at": end,
            "recorded_at": sim.recorded(end),
        })
        if initial:
            self.event("signup_completed", when, session_id, {"country": COUNTRIES[self.market]})
            self.event("onboarding_started", when + (end - when) // 24, session_id)
            if sim.chance(.71 + .05 * sin(self.market) + self.surface_effect("onboarding_redesign", when)):
                self.event("onboarding_completed", when + (end - when) // 12, session_id)
                self.onboarded = True
                sim.stats["onboarded"] += 1
        if not self.project:
            project_effect = self.surface_effect("project_creation_ui", when)
            if sim.chance((.57 if self.onboarded else .10) + project_effect):
                self.event("project_created", when + (end - when) // 8, session_id)
                self.project = True
                sim.stats["users_created_project"] += 1
        notification_effect = self.surface_effect("notification_timing", when)
        if not initial and sim.chance(.09 + notification_effect):
            self.event("notification_opened", when + (end - when) // 6, session_id)
        if self.project:
            recommendation_effect = self.surface_effect("feature_recommendations", when)
            if sim.chance(.10 + recommendation_effect):
                self.event("recommendation_clicked", when + (end - when) // 5, session_id)
        if self.project or not initial:
            count = int(sim.rng.integers(3, 7)) + int(sim.disrupts(when))
            for index in range(count):
                offset = (end - when) * (index + count) // (3 * count)
                action = str(sim.rng.choice(PRODUCT_ACTIONS)) if self.project else "dashboard_viewed"
                self.event(action, when + offset, session_id)
        self.checkout(when + (end - when) * 3 // 4, end, session_id)
        return end, notification_effect

    def visit_again(self, after, deadline, notification_effect):
        sim = self.sim
        age_days = (after - self.registered).days
        mean_days = 3.40 * (1 + age_days / 57) / (self.engagement * (1 + notification_effect))
        mean_days /= 1 + .16 * sin(2 * pi * (after.timetuple().tm_yday - 22) / 365.25)
        if sim.disrupts(after):
            mean_days *= .70
        time = after + max(1800, int(sim.rng.exponential(mean_days) * 86400)) * SECOND
        if time.weekday() >= 5 and sim.chance(.60):
            time += (7 - time.weekday()) * DAY
        return time if time < deadline else None

    def run(self):
        sim = self.sim
        when = self.registered
        sim.channels[self.channel.code] += 1
        sim.countries[COUNTRIES[self.market]] += 1
        sim.emit("users", {
            "id": self.user_id, "external_id": sim.external_id("users", self.user_id),
            "registered_at": when, "recorded_at": sim.recorded(when),
            "acquisition_channel_id": self.channel_index + 1,
        })
        sim.emit("subscriptions", {"id": self.user_id, "user_id": self.user_id, "recorded_at": sim.recorded(when)})
        if self.signup_variant:
            self.assignment("signup_simplification", when, self.signup_variant)
        self.change_plan("free", when)
        stop = sim.config.stop
        end, effect = self.visit(when, initial=True)
        lifetime = (52 if self.onboarded else 12) * self.channel.retention
        deadline = min(stop, when + float(sim.rng.gamma(1.4, lifetime / 1.4)) * DAY)
        next_visit = self.visit_again(end, deadline, effect)
        while next_visit is not None:
            end, effect = self.visit(next_visit)
            next_visit = self.visit_again(end, deadline, effect)
        if deadline < stop and sim.chance(.22):
            return_at = deadline + int(sim.rng.integers(30, 150)) * DAY
            return_deadline = min(stop, return_at + 24 * DAY)
            while return_at is not None and return_at < return_deadline:
                end, effect = self.visit(return_at)
                return_at = self.visit_again(end, return_deadline, effect)
        self.process_billing(stop)
        if self.version is None:
            sim.plans["ended"] += 1
        else:
            sim.plans[self.plan] += 1
            sim.mrr += self.version[2]
        sim.active_days.update(self.activity)
        sim.stats["users_ever_active"] += bool(self.activity)
        if self.activity:
            last = max(self.activity)
            sim.stats["last_wau"] += (sim.config.end - last).days < 7
            sim.stats["last_mau"] += (sim.config.end - last).days < 30
