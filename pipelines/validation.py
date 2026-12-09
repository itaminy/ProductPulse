"""Set-based validations against the staged table and accepted dimensions."""

from sqlalchemy import UniqueConstraint

from database.models import Base
from pipelines.staging import destination
from synthetic.export import SCHEMAS


def reject(conn, code, reason, condition, parameters=()):
    conn.execute(f"UPDATE incoming s SET issue = %s, reason = %s WHERE issue IS NULL AND ({condition})",
                 (code, reason, *parameters))


def validate_keys(conn, name):
    table = Base.metadata.tables.get(name)
    keys = ([("attempt_id",), ("user_id",)] if table is None else
            [tuple(table.primary_key.columns.keys()), *sorted(
                tuple(constraint.columns.keys()) for constraint in table.constraints
                if isinstance(constraint, UniqueConstraint)
                and all(column.computed is None for column in constraint.columns)
            )])
    if name == "experiment_variants":
        # The partial unique index for control variants has different semantics from row keys.
        reject(conn, "MULTIPLE_CONTROLS", "Experiment already has a different control variant.",
               """s.is_control AND EXISTS (SELECT 1 FROM public.experiment_variants v
                   WHERE v.experiment_id=s.experiment_id AND v.is_control AND v.code<>s.code)""")
    fields = SCHEMAS[name].names if table is not None else [
        "attempt_id", "occurred_at", "experiment_id", "variant_code", "completed", "user_id"
    ]
    exact = "ROW(" + ", ".join(f"s.{field}" for field in fields) + ") IS NOT DISTINCT FROM ROW("
    target = destination(name)
    for key in keys:
        match = " AND ".join(f"s.{field}=t.{field}" for field in key)
        against_target = exact + ", ".join(f"t.{field}" for field in fields) + ")"
        conn.execute(f"""UPDATE incoming s
            SET issue = CASE WHEN {against_target} THEN 'DUPLICATE_EXACT' ELSE 'KEY_CONFLICT' END,
                reason = 'Key already exists in the destination.'
            FROM {target} t WHERE s.issue IS NULL AND {match}""")
        key_fields = ", ".join(key)
        non_null = " AND ".join(f"{field} IS NOT NULL" for field in key)
        conn.execute(f"""WITH ranked AS (
            SELECT ordinal, min(ordinal) OVER (PARTITION BY {key_fields}) AS first_ordinal
            FROM incoming WHERE issue IS NULL AND {non_null}
        )
        UPDATE incoming s
        SET issue = CASE WHEN {against_target} THEN 'DUPLICATE_EXACT' ELSE 'KEY_CONFLICT' END,
            reason = 'Key is repeated in the source.'
        FROM ranked r JOIN incoming t ON t.ordinal=r.first_ordinal
        WHERE s.ordinal=r.ordinal AND r.ordinal<>r.first_ordinal""")
    if name == "experiment_variants":
        reject(conn, "MULTIPLE_CONTROLS", "Only the first valid control variant is accepted.",
               """s.is_control AND EXISTS (SELECT 1 FROM incoming v WHERE v.issue IS NULL
                   AND v.is_control AND v.experiment_id=s.experiment_id AND v.ordinal<s.ordinal)""")


def validate_references(conn, name):
    table = Base.metadata.tables.get(name)
    if table is None:
        conn.execute("""UPDATE incoming s SET experiment_id=e.id
            FROM public.experiments e WHERE e.code=s.experiment_code""")
        reject(conn, "UNKNOWN_REFERENCE", "Unknown experiment or variant.",
               """s.experiment_id IS NULL OR NOT EXISTS (
                   SELECT 1 FROM public.experiment_variants v
                   WHERE (v.experiment_id,v.code)=(s.experiment_id,s.variant_code))""")
        return
    for key in sorted(table.foreign_key_constraints,
                      key=lambda key: (key.referred_table.name == "sessions", key.name)):
        if key.referred_table.name == name:
            continue  # Refunds are validated after staging and inserting eligible charges.
        defined = " AND ".join(f"s.{item.parent.name} IS NOT NULL" for item in key.elements)
        match = " AND ".join(f"s.{item.parent.name}=t.{item.column.name}" for item in key.elements)
        code = "SESSION_OWNER" if name == "events" and key.referred_table.name == "sessions" else "UNKNOWN_REFERENCE"
        reject(conn, code, f"Missing or inconsistent reference to {key.referred_table.name}.",
               f"{defined} AND NOT EXISTS (SELECT 1 FROM public.{key.referred_table.name} t WHERE {match})")


WINDOW_FIELD = {
    "users": "registered_at", "sessions": "started_at", "events": "occurred_at",
    "plan_versions": "effective_at", "subscription_events": "effective_at",
    "payments": "occurred_at", "experiments": "started_at",
    "experiment_assignments": "assigned_at", "signup_attempts": "occurred_at",
}

RULES = {
    "currencies": [("INVALID_CURRENCY", "Expected a three-letter currency code.", "code !~ '^[A-Z]{3}$'")],
    "sessions": [("INVALID_SESSION_TIME", "Session ends before it starts or starts before registration.",
                  """ended_at < started_at OR EXISTS (SELECT 1 FROM public.users u
                      WHERE u.id=s.user_id AND s.started_at<u.registered_at)""")],
    "events": [
        ("INVALID_EVENT_TIME", "Event occurred before registration.",
         "EXISTS (SELECT 1 FROM public.users u WHERE u.id=s.user_id AND s.occurred_at<u.registered_at)"),
        ("OUTSIDE_SESSION", "Event timestamp is outside its session.", """EXISTS (
            SELECT 1 FROM public.sessions v WHERE v.id=s.session_id AND
            (s.occurred_at<v.started_at OR s.occurred_at>v.ended_at))"""),
    ],
    "plan_versions": [
        ("INVALID_MONEY", "Plan price cannot be negative.", "price < 0"),
        ("INVALID_CATEGORY", "Billing months must be positive.", "billing_months <= 0"),
    ],
    "subscription_events": [
        ("INVALID_SUBSCRIPTION_STATE", "Invalid subscription status, sequence or plan.",
         "status NOT IN ('active','ended') OR (status='active')<>(plan_version_id IS NOT NULL) OR source_sequence<0"),
        ("INVALID_SUBSCRIPTION_TIME", "State precedes registration or its tariff version.",
         """EXISTS (SELECT 1 FROM public.subscriptions v JOIN public.users u ON u.id=v.user_id
              WHERE v.id=s.subscription_id AND s.effective_at<u.registered_at)
            OR EXISTS (SELECT 1 FROM public.plan_versions p
              WHERE p.id=s.plan_version_id AND p.effective_at>s.effective_at)"""),
    ],
    "payments": [
        ("INVALID_MONEY", "Payment amount must be positive.", "amount<=0"),
        ("INVALID_PAYMENT_KIND", "Payment kind and refund reference disagree.",
         "NOT ((kind='charge' AND refund_of_id IS NULL) OR (kind='refund' AND refund_of_id IS NOT NULL))"),
        ("INVALID_PAYMENT_TIME", "Payment precedes registration.",
         """EXISTS (SELECT 1 FROM public.subscriptions v JOIN public.users u ON u.id=v.user_id
              WHERE v.id=s.subscription_id AND s.occurred_at<u.registered_at)"""),
    ],
    "marketing_spend": [("INVALID_MONEY", "Marketing spend cannot be negative.", "amount<0")],
    "experiments": [("INVALID_EXPERIMENT_TIME", "Experiment end must follow start.", "ended_at<=started_at")],
    "experiment_assignments": [
        ("INVALID_ASSIGNMENT_TIME", "Assignment must be after registration and inside experiment.",
         """EXISTS (SELECT 1 FROM public.experiments e, public.users u
             WHERE e.id=s.experiment_id AND u.id=s.user_id AND
             (s.assigned_at<u.registered_at OR s.assigned_at<e.started_at OR s.assigned_at>=e.ended_at))"""),
        ("MISSING_CONTROL", "Experiment requires a control variant.", """NOT EXISTS (
            SELECT 1 FROM public.experiment_variants v WHERE v.experiment_id=s.experiment_id AND v.is_control)"""),
    ],
    "signup_attempts": [
        ("INVALID_SIGNUP_RESULT", "Only completed attempts have a registered user.",
         "completed<>(user_id IS NOT NULL)"),
        ("INVALID_ASSIGNMENT_TIME", "Attempt falls outside experiment.", """EXISTS (
           SELECT 1 FROM public.experiments e WHERE e.id=s.experiment_id
           AND (s.occurred_at<e.started_at OR s.occurred_at>=e.ended_at))"""),
        ("SIGNUP_ASSIGNMENT_MISMATCH", "Completed attempt must match registration and experiment assignment.",
         """s.completed AND NOT EXISTS (
             SELECT 1 FROM public.experiment_assignments a JOIN public.users u ON u.id=a.user_id
             WHERE (a.experiment_id,a.user_id,a.variant_code)=(s.experiment_id,s.user_id,s.variant_code)
             AND s.occurred_at<=u.registered_at AND s.occurred_at<=a.assigned_at)"""),
    ],
}


def validate(conn, source, name):
    field = WINDOW_FIELD.get(name)
    if field:
        reject(conn, "OUTSIDE_OBSERVATION", "Timestamp falls outside the declared source period.",
               f"s.{field}<%s OR s.{field}>=%s", (source.start, source.stop))
    if "recorded_at" in SCHEMAS[name].names and field:
        anchor = "COALESCE(s.ended_at,s.started_at)" if name == "sessions" else f"s.{field}"
        reject(conn, "BEFORE_OCCURRENCE", "Recorded timestamp precedes the underlying observation.",
               f"s.recorded_at<{anchor}")
    if name in ("sessions", "experiments"):
        operator = ">=" if name == "sessions" else ">"
        reject(conn, "OUTSIDE_OBSERVATION", "End timestamp exceeds the source period.",
               f"s.ended_at{operator}%s", (source.stop,))
    if name == "marketing_spend":
        reject(conn, "OUTSIDE_OBSERVATION", "Spend date falls outside the source period.",
               "s.spend_date<%s OR s.spend_date>=%s", (source.start.date(), source.stop.date()))
        reject(conn, "BEFORE_OCCURRENCE", "Spend was recorded before its UTC day.",
               "s.recorded_at::date<s.spend_date")
    if name == "subscriptions":
        reject(conn, "BEFORE_OCCURRENCE", "Subscription was recorded before user registration.",
               "EXISTS (SELECT 1 FROM public.users u WHERE u.id=s.user_id AND s.recorded_at<u.registered_at)")
    validate_references(conn, name)
    for code, reason, condition in RULES.get(name, ()):
        reject(conn, code, reason, condition)
    validate_keys(conn, name)
    if name == "subscription_events":
        reject(conn, "INVALID_SUBSCRIPTION_HISTORY", "Ending a subscription requires an earlier active snapshot.",
               """s.status='ended' AND NOT EXISTS (
                   SELECT 1 FROM public.subscription_events p WHERE p.subscription_id=s.subscription_id
                   AND p.status='active' AND (p.effective_at,p.source_sequence)<(s.effective_at,s.source_sequence)
               ) AND NOT EXISTS (
                   SELECT 1 FROM incoming p WHERE p.issue IS NULL AND p.subscription_id=s.subscription_id
                   AND p.status='active' AND (p.effective_at,p.source_sequence)<(s.effective_at,s.source_sequence)
               )""")
    if name == "payments":
        reject(conn, "MISSING_PAYMENT_OBLIGATION", "Charge requires an active paid price in the same currency.",
               """s.kind='charge' AND NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT h.status,h.plan_version_id FROM public.subscription_events h
                       WHERE h.subscription_id=s.subscription_id AND h.effective_at<=s.occurred_at
                       ORDER BY h.effective_at DESC,h.source_sequence DESC LIMIT 1
                   ) h JOIN public.plan_versions p ON p.id=h.plan_version_id
                   WHERE h.status='active' AND p.price>0 AND p.currency=s.currency AND p.price=s.amount
               )""")


def validate_refunds(conn):
    reject(conn, "INVALID_REFUND_TARGET", "Refund must follow a known charge for the same line and currency.",
           """s.kind='refund' AND NOT EXISTS (
               SELECT 1 FROM public.payments p WHERE p.id=s.refund_of_id AND p.kind='charge'
               AND p.subscription_id=s.subscription_id AND p.currency=s.currency AND p.occurred_at<=s.occurred_at
           )""")
    conn.execute("""WITH candidates AS (
        SELECT refund_of_id, sum(amount) AS amount FROM incoming
        WHERE issue IS NULL AND kind='refund' GROUP BY refund_of_id
    ), over_limit AS (
        SELECT c.refund_of_id FROM candidates c JOIN public.payments p ON p.id=c.refund_of_id
        WHERE c.amount+COALESCE((
            SELECT sum(r.amount) FROM public.payments r WHERE r.refund_of_id=c.refund_of_id
        ),0)>p.amount
    )
    UPDATE incoming s SET issue='EXCESS_REFUND',
        reason='New refund group plus posted refunds would exceed the original charge.'
    FROM over_limit x WHERE s.issue IS NULL AND s.kind='refund' AND s.refund_of_id=x.refund_of_id""")
