"""Create the initial PostgreSQL schema."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'acquisition_channels',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=128), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_acquisition_channels')),
        sa.UniqueConstraint('code', name=op.f('uq_acquisition_channels_code')),
    )
    op.create_table(
        'currencies',
        sa.Column('code', sa.String(length=3), nullable=False),
        sa.CheckConstraint("code ~ '^[A-Z]{3}$'", name=op.f('ck_currencies_code_format')),
        sa.PrimaryKeyConstraint('code', name=op.f('pk_currencies')),
    )
    op.create_table(
        'event_types',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('counts_as_activity', sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint('code', name=op.f('pk_event_types')),
    )
    op.create_table(
        'experiments',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('started_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('ended_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('ended_at > started_at', name=op.f('ck_experiments_time_order')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_experiments')),
        sa.UniqueConstraint('code', name=op.f('uq_experiments_code')),
    )
    op.create_table(
        'plans',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_plans')),
        sa.UniqueConstraint('code', name=op.f('uq_plans_code')),
    )
    op.create_table(
        'experiment_variants',
        sa.Column('experiment_id', sa.BigInteger(), nullable=False),
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.Column('is_control', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['experiment_id'], ['experiments.id'], name=op.f('fk_experiment_variants_experiment_id_experiments')),
        sa.PrimaryKeyConstraint('experiment_id', 'code', name=op.f('pk_experiment_variants')),
    )
    op.create_index('uq_experiment_variants_control', 'experiment_variants', ['experiment_id'], unique=True, postgresql_where=sa.text('is_control'))
    op.create_table(
        'marketing_spend',
        sa.Column('acquisition_channel_id', sa.BigInteger(), nullable=False),
        sa.Column('source', sa.String(length=64), nullable=False),
        sa.Column('external_id', sa.String(length=128), nullable=False),
        sa.Column('spend_date', sa.Date(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('amount', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name=op.f('ck_marketing_spend_amount')),
        sa.ForeignKeyConstraint(['acquisition_channel_id'], ['acquisition_channels.id'], name=op.f('fk_marketing_spend_acquisition_channel_id_acquisition_channels')),
        sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_marketing_spend_currency_currencies')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_marketing_spend')),
        sa.UniqueConstraint('source', 'external_id', name=op.f('uq_marketing_spend_source')),
    )
    op.create_index('ix_marketing_spend_channel_day_currency', 'marketing_spend', ['acquisition_channel_id', 'spend_date', 'currency'], unique=False)
    op.create_table(
        'plan_versions',
        sa.Column('plan_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(length=128), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('billing_months', sa.SmallInteger(), nullable=False),
        sa.Column('price', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('effective_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name=op.f('ck_plan_versions_price')),
        sa.CheckConstraint('billing_months > 0', name=op.f('ck_plan_versions_billing_months')),
        sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_plan_versions_currency_currencies')),
        sa.ForeignKeyConstraint(['plan_id'], ['plans.id'], name=op.f('fk_plan_versions_plan_id_plans')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_plan_versions')),
        sa.UniqueConstraint('plan_id', 'currency', 'billing_months', 'effective_at', name=op.f('uq_plan_versions_plan_id')),
    )
    op.create_table(
        'users',
        sa.Column('external_id', sa.Uuid(), nullable=False),
        sa.Column('registered_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('acquisition_channel_id', sa.BigInteger(), nullable=True),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['acquisition_channel_id'], ['acquisition_channels.id'], name=op.f('fk_users_acquisition_channel_id_acquisition_channels')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
        sa.UniqueConstraint('external_id', name=op.f('uq_users_external_id')),
    )
    op.create_index('ix_users_acquisition', 'users', ['acquisition_channel_id', 'registered_at'], unique=False)
    op.create_index('ix_users_registered_at', 'users', ['registered_at'], unique=False)
    op.create_table(
        'experiment_assignments',
        sa.Column('experiment_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('variant_code', sa.String(length=64), nullable=False),
        sa.Column('assigned_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['experiment_id', 'variant_code'], ['experiment_variants.experiment_id', 'experiment_variants.code'], name=op.f('fk_experiment_assignments_experiment_id_experiment_variants')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_experiment_assignments_user_id_users')),
        sa.PrimaryKeyConstraint('experiment_id', 'user_id', name=op.f('pk_experiment_assignments')),
    )
    op.create_index('ix_experiment_assignments_user', 'experiment_assignments', ['user_id'], unique=False)
    op.create_index('ix_experiment_assignments_variant_time', 'experiment_assignments', ['experiment_id', 'variant_code', 'assigned_at'], unique=False)
    op.create_table(
        'sessions',
        sa.Column('external_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('started_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('ended_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('ended_at >= started_at', name=op.f('ck_sessions_time_order')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_sessions_user_id_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions')),
        sa.UniqueConstraint('external_id', name=op.f('uq_sessions_external_id')),
        sa.UniqueConstraint('id', 'user_id', name='uq_sessions_id_user'),
    )
    op.create_index('ix_sessions_user_started', 'sessions', ['user_id', 'started_at'], unique=False)
    op.create_table(
        'subscriptions',
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_subscriptions_user_id_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_subscriptions')),
        sa.UniqueConstraint('user_id', name=op.f('uq_subscriptions_user_id')),
    )
    op.create_table(
        'events',
        sa.Column('external_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('session_id', sa.BigInteger(), nullable=True),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('occurred_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('properties', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("jsonb_typeof(properties) = 'object'", name=op.f('ck_events_properties_object')),
        sa.ForeignKeyConstraint(['event_type'], ['event_types.code'], name=op.f('fk_events_event_type_event_types')),
        sa.ForeignKeyConstraint(['session_id', 'user_id'], ['sessions.id', 'sessions.user_id'], name=op.f('fk_events_session_id_sessions')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_events_user_id_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_events')),
        sa.UniqueConstraint('external_id', name=op.f('uq_events_external_id')),
    )
    op.create_index('ix_events_session_user', 'events', ['session_id', 'user_id'], unique=False, postgresql_where=sa.text('session_id IS NOT NULL'))
    op.create_index('ix_events_time_brin', 'events', ['occurred_at'], unique=False, postgresql_using='brin')
    op.create_index('ix_events_type_time_user', 'events', ['event_type', 'occurred_at', 'user_id'], unique=False)
    op.create_index('ix_events_user_time', 'events', ['user_id', 'occurred_at', 'external_id'], unique=False)
    op.create_table(
        'payments',
        sa.Column('subscription_id', sa.BigInteger(), nullable=False),
        sa.Column('provider', sa.String(length=64), nullable=False),
        sa.Column('external_id', sa.String(length=128), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('refund_of_id', sa.BigInteger(), nullable=True),
        sa.Column('refund_target_kind', sa.String(length=16), sa.Computed("'charge'::character varying", persisted=True), nullable=False),
        sa.Column('amount', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('occurred_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(kind = 'refund' AND refund_of_id IS NOT NULL) OR (kind = 'charge' AND refund_of_id IS NULL)", name=op.f('ck_payments_kind_and_reference')),
        sa.CheckConstraint("amount > 0 AND amount <> 'NaN'::numeric", name=op.f('ck_payments_amount')),
        sa.ForeignKeyConstraint(['currency'], ['currencies.code'], name=op.f('fk_payments_currency_currencies')),
        sa.ForeignKeyConstraint(['refund_of_id', 'subscription_id', 'currency', 'refund_target_kind'], ['payments.id', 'payments.subscription_id', 'payments.currency', 'payments.kind'], name='fk_payments_original_charge'),
        sa.ForeignKeyConstraint(['subscription_id'], ['subscriptions.id'], name=op.f('fk_payments_subscription_id_subscriptions')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_payments')),
        sa.UniqueConstraint('id', 'subscription_id', 'currency', 'kind', name='uq_payments_refund_target'),
        sa.UniqueConstraint('provider', 'external_id', name=op.f('uq_payments_provider')),
    )
    op.create_index('ix_payments_currency_time', 'payments', ['currency', 'occurred_at'], unique=False)
    op.create_index('ix_payments_refund_of', 'payments', ['refund_of_id'], unique=False)
    op.create_index('ix_payments_subscription_time', 'payments', ['subscription_id', 'occurred_at'], unique=False)
    op.create_table(
        'subscription_events',
        sa.Column('external_id', sa.Uuid(), nullable=False),
        sa.Column('subscription_id', sa.BigInteger(), nullable=False),
        sa.Column('plan_version_id', sa.BigInteger(), nullable=True),
        sa.Column('effective_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('source_sequence', sa.BigInteger(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column('recorded_at', sa.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(status = 'active') = (plan_version_id IS NOT NULL)", name=op.f('ck_subscription_events_active_plan')),
        sa.CheckConstraint("status IN ('active', 'ended')", name=op.f('ck_subscription_events_status')),
        sa.CheckConstraint('source_sequence >= 0', name=op.f('ck_subscription_events_source_sequence')),
        sa.ForeignKeyConstraint(['plan_version_id'], ['plan_versions.id'], name=op.f('fk_subscription_events_plan_version_id_plan_versions')),
        sa.ForeignKeyConstraint(['subscription_id'], ['subscriptions.id'], name=op.f('fk_subscription_events_subscription_id_subscriptions')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_subscription_events')),
        sa.UniqueConstraint('external_id', name=op.f('uq_subscription_events_external_id')),
        sa.UniqueConstraint('subscription_id', 'effective_at', 'source_sequence', name=op.f('uq_subscription_events_subscription_id')),
    )
    op.create_index('ix_subscription_events_effective', 'subscription_events', ['effective_at'], unique=False)
    op.create_index('ix_subscription_events_plan_version', 'subscription_events', ['plan_version_id'], unique=False)


def downgrade():
    op.drop_table('subscription_events')
    op.drop_table('payments')
    op.drop_table('events')
    op.drop_table('subscriptions')
    op.drop_table('sessions')
    op.drop_table('experiment_assignments')
    op.drop_table('users')
    op.drop_table('plan_versions')
    op.drop_table('marketing_spend')
    op.drop_table('experiment_variants')
    op.drop_table('plans')
    op.drop_table('experiments')
    op.drop_table('event_types')
    op.drop_table('currencies')
    op.drop_table('acquisition_channels')
