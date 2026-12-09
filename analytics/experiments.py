from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from statistics import mean
from typing import TypedDict

from psycopg.types.json import Jsonb

from analytics.core import sql_source
from analytics.experiment_statistics import binary_counts, holm, quantitative, srm


@dataclass(frozen=True)
class Design:
    title: str
    hypothesis: str
    primary: str
    event: str | None = None
    signup: bool = False
    horizon: int = 1
    shares: tuple[tuple[str, float], ...] = (("control", .5), ("treatment", .5))
    control: str = "control"


# Analysis metadata and allocation documented from the generator protocol.
# The statistical engine never imports simulation parameters or ground truth.
DESIGNS = {
    "signup_simplification": Design("Signup Simplification", "Simpler signup changes completion.", "Sign-up Conversion", signup=True, horizon=0),
    "onboarding_redesign": Design("Onboarding Redesign", "Redesigned onboarding changes completion.", "Onboarding Completion", "onboarding_completed"),
    "onboarding_checklist": Design("Onboarding Checklist", "A checklist changes onboarding completion.", "Onboarding Completion", "onboarding_completed"),
    "project_creation_ui": Design("Project Creation UI", "The project creation interface changes activation.", "Activation Rate", "project_created"),
    "project_templates": Design("Project Templates", "Starter templates change activation.", "Activation Rate", "project_created"),
    "pricing_page": Design("Pricing Page", "The pricing page changes checkout initiation.", "Checkout Initiation", "checkout_started"),
    "pricing_comparison": Design("Pricing Comparison", "A pricing comparison changes checkout initiation.", "Checkout Initiation", "checkout_started"),
    "checkout_redesign": Design("Checkout Redesign", "Checkout redesign changes successful purchase.", "Purchase Conversion"),
    "checkout_summary": Design("Checkout Summary", "A checkout summary changes successful purchase.", "Purchase Conversion"),
    "notification_timing": Design("Notification Timing", "Notification timing changes notification opens.", "Notification Opens", "notification_opened"),
    "feature_recommendations": Design("Feature Recommendations", "Product recommendations change recommendation clicks.", "Recommendation Clicks", "recommendation_clicked"),
    "notification_digest": Design("Notification Digest", "A digest changes notification opens.", "Notification Opens", "notification_opened"),
    "starter_recommendations": Design("Starter Recommendations", "Starter recommendations change recommendation clicks.", "Recommendation Clicks", "recommendation_clicked"),
    "project_shortcuts": Design("Project Shortcuts", "Project shortcuts change activation.", "Activation Rate", "project_created"),
    "onboarding_guidance": Design("Onboarding Guidance", "Additional guidance changes onboarding completion.", "Onboarding Completion", "onboarding_completed"),
}


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    role: str = "exploratory"
    unit: str = "ratio"


SECONDARY = (
    Metric("activated", "Activation Rate"),
    Metric("first_paid", "First Payment Conversion"),
    Metric("retained", "Return on Last Observation Day"),
    Metric("revenue", "Net Cash per User", unit="USD"),
    Metric("visits", "Sessions per User", unit="sessions"),
    Metric("tasks", "Tasks per User", unit="tasks"),
    Metric("duration_seconds", "Mean Session Duration per Visiting User", unit="seconds"),
    Metric("payment_failure", "Users with Payment Failure", "guardrail"),
)


class Variant(TypedDict):
    variant: str
    is_control: bool
    assignments: int
    mature: int
    expected_share: float | None
    observed_share: float | None


class Comparison(TypedDict):
    metric: str
    role: str
    unit: str
    control: str
    treatment: str
    control_n: int
    treatment_n: int
    control_events: int | None
    treatment_events: int | None
    control_value: float | None
    treatment_value: float | None
    effect: float | None
    uplift: float | None
    p_value: float | None
    adjusted_p: float | None
    ci_low: float | None
    ci_high: float | None
    method: str
    result: str


class Trend(TypedDict):
    day: date
    variant: str
    assignments: int
    mature: int
    successes: int
    value: float | None


class ExperimentResult(TypedDict):
    code: str
    title: str
    hypothesis: str | None
    primary_metric: str | None
    unit: str | None
    start: datetime
    end: datetime | None
    as_of: datetime
    status: str
    horizon: int | None
    alpha: float
    assignments: int
    immature: int
    historical_target_events: int
    overlap_participants: int
    guardrail_available: bool
    srm_p: float | None
    srm_method: str
    srm_flag: bool
    provisional: bool
    exploratory: bool
    warnings: list[str]
    quality_issue: bool
    variants: list[Variant]
    comparisons: list[Comparison]
    trends: list[Trend]


def analyze_comparison(metric, control, treatment, groups, alpha):
    left, right = ([r for r in groups.get(arm, ()) if r[metric.key] is not None] for arm in (control, treatment))
    if metric.unit == "ratio":
        n0, n1 = [sum(row.get("frequency", 1) for row in rows) for rows in (left, right)]
        k0, k1 = [sum(row[metric.key] * row.get("frequency", 1) for row in rows) for rows in (left, right)]
        p, low, high, method = binary_counts(k0, n0, k1, n1, alpha)
        left_value, right_value = (k0 / n0 if n0 else None), (k1 / n1 if n1 else None)
    else:
        values = [[row[metric.key] for row in rows] for rows in (left, right)]
        n0, n1 = map(len, values)
        k0 = k1 = None
        p, low, high, method = quantitative(*values, alpha)
        left_value, right_value = [float(mean(group)) if group else None for group in values]
    effect = right_value - left_value if left_value is not None and right_value is not None else None
    return Comparison(
        metric=metric.label, role=metric.role, unit=metric.unit, control=control, treatment=treatment,
        control_n=n0, treatment_n=n1, control_events=k0 if n0 else None,
        treatment_events=k1 if n1 else None, control_value=left_value, treatment_value=right_value,
        effect=effect, uplift=effect / left_value if effect is not None and left_value is not None and left_value > 0 else None,
        p_value=p, adjusted_p=None, ci_low=low, ci_high=high, method=method, result="Insufficient data",
    )


def trend_points(rows, variants):
    if not rows:
        return []
    daily = defaultdict(Counter)
    for row in rows:
        if row["invalid"]:
            continue
        day = row["assigned_at"].date()
        daily[(day, row["variant"])]["assignments"] += 1
        if row["mature"] and row["primary_value"] is not None:
            daily[(day, row["variant"])]["mature"] += 1
            daily[(day, row["variant"])]["successes"] += row["primary_value"]
    running = {variant: Counter() for variant in variants}
    points = []
    day, end = rows[0]["assigned_at"].date(), rows[-1]["assigned_at"].date()
    while day <= end:
        for variant, totals in running.items():
            totals.update(daily.get((day, variant), ()))
            points.append(Trend(day=day, variant=variant, assignments=totals["assignments"],
                                mature=totals["mature"], successes=totals["successes"],
                                value=totals["successes"]/totals["mature"] if totals["mature"] else None))
        day += timedelta(days=1)
    return points


def summarize(entry, arms, rows, design, cutoff, horizon_override, alpha, detailed):
    status = ("scheduled" if cutoff <= entry["started_at"] else
              "completed" if entry["ended_at"] and cutoff >= entry["ended_at"] else "running")
    counts = Counter()
    for row in rows:
        if not row["invalid"]:
            counts[row["variant"]] += row.get("frequency", 1)
    control = [arm["variant"] for arm in arms if arm["is_control"]]
    expected = dict(design.shares) if design else {}
    weights_known = {arm["variant"] for arm in arms} == expected.keys() and bool(expected)
    counts_by_arm = [counts[arm["variant"]] for arm in arms]
    srm_p, srm_method, srm_flag = srm(counts_by_arm, [expected[arm["variant"]] for arm in arms] if weights_known else [])
    groups = defaultdict(list)
    for row in rows:
        if row["mature"]:
            groups[row["variant"]].append(row)
    mature_counts = {arm["variant"]: sum(row.get("frequency", 1) for row in groups[arm["variant"]]) for arm in arms}
    horizon = None if design is None else (0 if design.signup else horizon_override or design.horizon)
    issue_messages = []
    if not design:
        issue_messages.append("Analysis protocol and primary metric unavailable.")
    if len(control) != 1 or len(arms) < 2:
        issue_messages.append("Exactly one control and at least one treatment are required.")
    elif design and control[0] != design.control:
        issue_messages.append("The recorded control disagrees with the analysis protocol.")
    if not weights_known:
        issue_messages.append("Expected allocation unavailable for this variant roster.")
    if any(row["invalid"] or row["link_mismatch"] for row in rows):
        issue_messages.append("Invalid assignment timestamps or signup linkage detected.")
    if any(row["mature"] and row["primary_value"] is None for row in rows):
        issue_messages.append("Primary outcomes are missing for one or more mature assignments.")
    if srm_flag:
        issue_messages.append("Sample ratio mismatch at the 1% threshold.")
    immature = sum(row.get("frequency", 1) for row in rows if not row["mature"] and not row["invalid"])
    observed = min((row["observed"] for row in rows), default=cutoff)
    provisional = status != "completed" or immature > 0 or bool(entry["ended_at"] and horizon is not None and
        entry["ended_at"] + timedelta(days=horizon) > observed)
    exploratory = bool(design and horizon_override is not None and horizon != design.horizon)
    warnings = issue_messages.copy()
    if provisional:
        warnings.append("Preliminary result. Recruitment or follow-up is incomplete.")
    if counts and min(mature_counts.values(), default=0) < 20:
        warnings.append("At least one arm has fewer than 20 mature assignments.")
    if exploratory:
        warnings.append("The selected horizon differs from the analysis protocol. Interpret it as exploratory.")
    if design and design.signup:
        warnings.append("No guardrails for the attempt-level population. The source only records signup completion.")
    comparisons = []
    if design and len(control) == 1:
        metrics = [Metric("primary_value", design.primary, "primary")]
        if detailed and not design.signup:
            metrics += [metric for metric in SECONDARY if metric.label != design.primary and
                        (metric.key != "retained" or horizon >= 2)]
        comparisons = [analyze_comparison(metric, control[0], arm["variant"], groups, alpha)
                       for metric in metrics for arm in arms if not arm["is_control"]]
        for role in ("primary", "guardrail", "exploratory"):
            family = [row for row in comparisons if row["role"] == role]
            adjusted = holm([row["p_value"] for row in family])
            for result, p in zip(family, adjusted, strict=True):
                result["adjusted_p"] = p
                if issue_messages:
                    result["result"] = "Data quality issue"
                elif p is not None:
                    result["result"] = ("Not statistically significant" if p >= alpha else
                                        "Significant positive effect" if result["effect"] > 0 else "Significant negative effect")
                    if role == "primary" and p < alpha and result["ci_low"] is not None and result["ci_low"] <= 0 <= result["ci_high"]:
                        result["result"] = "Borderline · inconclusive"
                        warnings.append("A primary p-value crosses alpha while the interval includes zero. Treat the result as borderline.")
    return ExperimentResult(
        code=entry["code"], title=design.title if design else entry["code"], hypothesis=design.hypothesis if design else None,
        primary_metric=design.primary if design else None, unit=("signup attempt" if design.signup else "user") if design else None,
        start=entry["started_at"], end=entry["ended_at"], as_of=cutoff, status=status, horizon=horizon, alpha=alpha,
        assignments=sum(row.get("frequency", 1) for row in rows), immature=immature,
        historical_target_events=sum(row.get("frequency", 1) for row in rows if row["pre_assignment"]),
        overlap_participants=sum(row.get("frequency", 1) for row in rows if row["overlaps"]),
        guardrail_available=bool(design and not design.signup),
        srm_p=srm_p, srm_method=srm_method, srm_flag=srm_flag, provisional=provisional, exploratory=exploratory,
        warnings=warnings, quality_issue=bool(issue_messages),
        variants=[Variant(**arm, assignments=counts[arm["variant"]], mature=mature_counts[arm["variant"]],
                          observed_share=counts[arm["variant"]]/sum(counts.values()) if counts else None,
                          expected_share=expected[arm["variant"]] if weights_known else None) for arm in arms],
        comparisons=comparisons, trends=trend_points(rows, [arm["variant"] for arm in arms]) if detailed else [],
    )


def analyze(conn, as_of=None, code=None, horizon=None, alpha=.05):
    if as_of is None:
        row = conn.execute("""SELECT max((s.manifest->'parameters'->>'end')::date + 1) AS end
            FROM etl.sources s JOIN etl.runs r ON r.source_id=s.fingerprint AND r.status='succeeded'""").fetchone()
        as_of = row["end"] or datetime.now(timezone.utc).date()
    cutoff = datetime.combine(as_of, time.min, timezone.utc)
    entries = conn.execute("""SELECT id, code, started_at, ended_at FROM experiments
        WHERE recorded_at <= %(cutoff)s AND (%(code)s::text IS NULL OR code = %(code)s)
        ORDER BY started_at, code""", {"cutoff": cutoff, "code": code}).fetchall()
    variants = defaultdict(list)
    if entries:
        for arm in conn.execute("""SELECT experiment_id, code AS variant, is_control FROM experiment_variants
            WHERE experiment_id = ANY(%s) ORDER BY is_control DESC, code""", ([e["id"] for e in entries],)):
            variants[arm["experiment_id"]].append({"variant": arm["variant"], "is_control": arm["is_control"]})
    protocol = []
    for entry in entries:
        key = entry["code"]
        if key not in DESIGNS:
            continue
        design = DESIGNS[key]
        protocol.append(dict(code=key, signup=design.signup, event_code=design.event,
                             horizon=0 if design.signup else horizon or design.horizon,
                             primary_metric="payment" if design.event is None and not design.signup else "event"))
    samples = defaultdict(list)
    if protocol:
        detailed = code is not None
        source = sql_source("experiment_samples")
        if detailed:
            source += "\nORDER BY code, assigned_at, variant"
        else:
            keys = 'code, variant, invalid, link_mismatch, mature, observed, primary_value, pre_assignment, "overlaps"'
            source = f"SELECT {keys}, count(*) AS frequency FROM ({source}) samples GROUP BY {keys}"
        for row in conn.execute(source, {
            "protocol": Jsonb(protocol), "as_of": cutoff, "detailed": detailed,
        }):
            samples[row["code"]].append(row)
    return [summarize(e, variants[e["id"]], samples[e["code"]], DESIGNS.get(e["code"]),
                      cutoff, horizon, alpha, code is not None) for e in entries]
