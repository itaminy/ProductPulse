from decimal import Decimal
from typing import TypedDict

from analytics.core import Query


FUNNELS = {
    "onboarding": ("registration", "onboarding_started", "onboarding_completed", "project_created"),
    "tasks": ("registration", "project_created", "task_created", "task_completed"),
    "checkout": ("pricing_viewed", "checkout_started", "successful_payment"),
    "activation": ("registration", "project_created", "successful_payment"),
}


class FunnelStep(TypedDict):
    step: int
    stage: str
    users: int
    entrants: int
    censored_entrants: int
    entrance_period_complete: bool
    adjacent_conversion: Decimal | None
    overall_conversion: Decimal | None
    lost_users: int | None
    loss_rate: Decimal | None
    mean_transition_seconds: Decimal | None
    median_transition_seconds: Decimal | None


FUNNEL = Query[FunnelStep]("funnels")


def funnel_parameters(name: str, mode: str, window_hours: int):
    if name not in FUNNELS or mode not in ("strict", "independent") or not 1 <= window_hours <= 87600:
        raise ValueError("Invalid funnel, mode or observation window.")
    return {"steps": list(FUNNELS[name]), "funnel_mode": mode, "window_hours": window_hours,
            "first_payment_only": name == "activation"}
