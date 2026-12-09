"""PostgreSQL mappings for the analytical source tables."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = sa.MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })
    type_annotation_map = {
        datetime: sa.TIMESTAMP(timezone=True),
        Decimal: sa.Numeric(20, 6),
        int: sa.BigInteger,
    }


class SurrogateKey:
    id: Mapped[int] = mapped_column(sa.Identity(), primary_key=True)


class Recorded:
    recorded_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())


class Currency(Base):
    __tablename__ = "currencies"
    __table_args__ = (sa.CheckConstraint("code ~ '^[A-Z]{3}$'", name="code_format"),)

    code: Mapped[str] = mapped_column(sa.String(3), primary_key=True)


class AcquisitionChannel(SurrogateKey, Base):
    __tablename__ = "acquisition_channels"

    code: Mapped[str] = mapped_column(sa.String(64), unique=True)
    name: Mapped[str] = mapped_column(sa.String(128))


class User(SurrogateKey, Recorded, Base):
    __tablename__ = "users"
    __table_args__ = (
        sa.Index("ix_users_acquisition", "acquisition_channel_id", "registered_at"),
        sa.Index("ix_users_registered_at", "registered_at"),
    )

    external_id: Mapped[UUID] = mapped_column(unique=True)
    registered_at: Mapped[datetime]
    acquisition_channel_id: Mapped[int | None] = mapped_column(sa.ForeignKey("acquisition_channels.id"))


class Session(SurrogateKey, Recorded, Base):
    __tablename__ = "sessions"
    __table_args__ = (
        sa.UniqueConstraint("id", "user_id", name="uq_sessions_id_user"),
        sa.CheckConstraint("ended_at >= started_at", name="time_order"),
        sa.Index("ix_sessions_user_started", "user_id", "started_at"),
    )

    external_id: Mapped[UUID] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id"))
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]


class EventType(Base):
    __tablename__ = "event_types"

    code: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    counts_as_activity: Mapped[bool]


class Event(SurrogateKey, Recorded, Base):
    __tablename__ = "events"
    __table_args__ = (
        sa.ForeignKeyConstraint(["session_id", "user_id"], ["sessions.id", "sessions.user_id"]),
        sa.CheckConstraint("jsonb_typeof(properties) = 'object'", name="properties_object"),
        sa.Index("ix_events_type_time_user", "event_type", "occurred_at", "user_id"),
        sa.Index("ix_events_user_time", "user_id", "occurred_at", "external_id"),
        sa.Index("ix_events_session_user", "session_id", "user_id",
                 postgresql_where=sa.text("session_id IS NOT NULL")),
        sa.Index("ix_events_time_brin", "occurred_at", postgresql_using="brin"),
    )

    external_id: Mapped[UUID] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id"))
    session_id: Mapped[int | None]
    event_type: Mapped[str] = mapped_column(sa.ForeignKey("event_types.code"))
    occurred_at: Mapped[datetime]
    properties: Mapped[dict] = mapped_column(JSONB, server_default=sa.text("'{}'::jsonb"))


class Plan(SurrogateKey, Base):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(sa.String(64), unique=True)


class PlanVersion(SurrogateKey, Recorded, Base):
    __tablename__ = "plan_versions"
    __table_args__ = (
        sa.UniqueConstraint("plan_id", "currency", "billing_months", "effective_at"),
        sa.CheckConstraint("billing_months > 0", name="billing_months"),
        sa.CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name="price"),
    )

    plan_id: Mapped[int] = mapped_column(sa.ForeignKey("plans.id"))
    name: Mapped[str] = mapped_column(sa.String(128))
    currency: Mapped[str] = mapped_column(sa.ForeignKey("currencies.code"))
    billing_months: Mapped[int] = mapped_column(sa.SmallInteger)
    price: Mapped[Decimal]
    effective_at: Mapped[datetime]


class Subscription(SurrogateKey, Recorded, Base):
    __tablename__ = "subscriptions"

    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id"), unique=True)


class SubscriptionEvent(SurrogateKey, Recorded, Base):
    __tablename__ = "subscription_events"
    __table_args__ = (
        sa.UniqueConstraint("subscription_id", "effective_at", "source_sequence"),
        sa.CheckConstraint("source_sequence >= 0", name="source_sequence"),
        sa.CheckConstraint("status IN ('active', 'ended')", name="status"),
        sa.CheckConstraint(
            "(status = 'active') = (plan_version_id IS NOT NULL)", name="active_plan"
        ),
        sa.Index("ix_subscription_events_plan_version", "plan_version_id"),
        sa.Index("ix_subscription_events_effective", "effective_at"),
    )

    external_id: Mapped[UUID] = mapped_column(unique=True)
    subscription_id: Mapped[int] = mapped_column(sa.ForeignKey("subscriptions.id"))
    plan_version_id: Mapped[int | None] = mapped_column(sa.ForeignKey("plan_versions.id"))
    effective_at: Mapped[datetime]
    source_sequence: Mapped[int]
    status: Mapped[str] = mapped_column(sa.String(16))


class Payment(SurrogateKey, Recorded, Base):
    __tablename__ = "payments"
    __table_args__ = (
        sa.UniqueConstraint("provider", "external_id"),
        sa.UniqueConstraint("id", "subscription_id", "currency", "kind",
                            name="uq_payments_refund_target"),
        sa.ForeignKeyConstraint(
            ["refund_of_id", "subscription_id", "currency", "refund_target_kind"],
            ["payments.id", "payments.subscription_id", "payments.currency", "payments.kind"],
            name="fk_payments_original_charge",
        ),
        sa.CheckConstraint(
            "(kind = 'refund' AND refund_of_id IS NOT NULL) OR "
            "(kind = 'charge' AND refund_of_id IS NULL)", name="kind_and_reference"
        ),
        sa.CheckConstraint("amount > 0 AND amount <> 'NaN'::numeric", name="amount"),
        sa.Index("ix_payments_currency_time", "currency", "occurred_at"),
        sa.Index("ix_payments_subscription_time", "subscription_id", "occurred_at"),
        sa.Index("ix_payments_refund_of", "refund_of_id"),
    )

    subscription_id: Mapped[int] = mapped_column(sa.ForeignKey("subscriptions.id"))
    provider: Mapped[str] = mapped_column(sa.String(64))
    external_id: Mapped[str] = mapped_column(sa.String(128))
    currency: Mapped[str] = mapped_column(sa.ForeignKey("currencies.code"))
    kind: Mapped[str] = mapped_column(sa.String(16))
    refund_of_id: Mapped[int | None]
    refund_target_kind: Mapped[str] = mapped_column(
        sa.String(16), sa.Computed("'charge'::character varying", persisted=True)
    )
    amount: Mapped[Decimal]
    occurred_at: Mapped[datetime]


class MarketingSpend(SurrogateKey, Recorded, Base):
    __tablename__ = "marketing_spend"
    __table_args__ = (
        sa.UniqueConstraint("source", "external_id"),
        sa.CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name="amount"),
        sa.Index("ix_marketing_spend_channel_day_currency", "acquisition_channel_id", "spend_date", "currency"),
    )

    acquisition_channel_id: Mapped[int] = mapped_column(sa.ForeignKey("acquisition_channels.id"))
    source: Mapped[str] = mapped_column(sa.String(64))
    external_id: Mapped[str] = mapped_column(sa.String(128))
    spend_date: Mapped[date]
    currency: Mapped[str] = mapped_column(sa.ForeignKey("currencies.code"))
    amount: Mapped[Decimal]


class Experiment(SurrogateKey, Recorded, Base):
    __tablename__ = "experiments"
    __table_args__ = (sa.CheckConstraint("ended_at > started_at", name="time_order"),)

    code: Mapped[str] = mapped_column(sa.String(64), unique=True)
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]


class ExperimentVariant(Base):
    __tablename__ = "experiment_variants"
    __table_args__ = (
        sa.Index("uq_experiment_variants_control", "experiment_id", unique=True,
                 postgresql_where=sa.text("is_control")),
    )

    experiment_id: Mapped[int] = mapped_column(sa.ForeignKey("experiments.id"), primary_key=True)
    code: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    is_control: Mapped[bool]


class ExperimentAssignment(Recorded, Base):
    __tablename__ = "experiment_assignments"
    __table_args__ = (
        sa.ForeignKeyConstraint(["experiment_id", "variant_code"],
                                ["experiment_variants.experiment_id", "experiment_variants.code"]),
        sa.Index("ix_experiment_assignments_variant_time", "experiment_id", "variant_code", "assigned_at"),
        sa.Index("ix_experiment_assignments_user", "user_id"),
    )

    experiment_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id"), primary_key=True)
    variant_code: Mapped[str] = mapped_column(sa.String(64))
    assigned_at: Mapped[datetime]
