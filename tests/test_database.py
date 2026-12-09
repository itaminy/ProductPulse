import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable, sort_tables_and_constraints

from database.models import Base


NOW = datetime(2025, 1, 1, tzinfo=timezone.utc)
TABLES = Base.metadata.tables


def test_schema_compiles_without_inter_table_cycles():
    ordered = sort_tables_and_constraints(TABLES.values())
    assert not ordered[-1][1], "Foreign keys must not require a separate creation pass"
    assert set(TABLES) == {
        "users", "acquisition_channels", "sessions", "events", "event_types", "currencies",
        "plans", "plan_versions", "subscriptions", "subscription_events", "payments",
        "marketing_spend", "experiments", "experiment_variants", "experiment_assignments",
    }
    dialect = postgresql.dialect()
    for table in TABLES.values():
        assert len(table.primary_key.columns) > 0
        sql = str(CreateTable(table).compile(dialect=dialect))
        for column in table.c:
            if column.name.endswith("_at"):
                assert column.type.timezone is True
        assert "FLOAT" not in sql
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))
    assert isinstance(TABLES["events"].c.properties.type, postgresql.JSONB)
    for table_name, column in [
        ("plan_versions", "price"), ("payments", "amount"), ("marketing_spend", "amount")
    ]:
        assert isinstance(TABLES[table_name].c[column].type, sa.Numeric)
        assert not TABLES[table_name].c[column].nullable


@pytest.fixture
def postgres():
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        pytest.skip("Set TEST_DATABASE_URL to a migrated disposable PostgreSQL database.")
    url = sa.make_url(value)
    assert url.drivername == "postgresql+psycopg"
    engine = sa.create_engine(url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                yield connection
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def insert(connection, table_name, **values):
    table = TABLES[table_name]
    statement = table.insert().values(**values)
    if "id" in table.c:
        return connection.execute(statement.returning(table.c.id)).scalar_one()
    connection.execute(statement)


def reject(connection, constraint, table_name, **values):
    with pytest.raises(sa.exc.IntegrityError) as error, connection.begin_nested():
        insert(connection, table_name, **values)
    assert error.value.orig.diag.constraint_name == constraint


def user(connection):
    return insert(connection, "users", external_id=uuid4(), registered_at=NOW)


def test_event_deduplication_owner_and_json(postgres):
    owner = user(postgres)
    other = user(postgres)
    session = insert(postgres, "sessions", external_id=uuid4(), user_id=owner, started_at=NOW)
    event_type = uuid4().hex
    insert(postgres, "event_types", code=event_type, counts_as_activity=True)
    event = {
        "external_id": uuid4(), "user_id": owner, "session_id": session,
        "event_type": event_type, "occurred_at": NOW,
    }
    insert(postgres, "events", **event)
    reject(postgres, "uq_events_external_id", "events", **event)
    event["external_id"] = uuid4()
    reject(postgres, "ck_events_properties_object", "events", **event, properties=[])
    event["user_id"] = other
    reject(postgres, "fk_events_session_id_sessions", "events", **event)


def test_subscription_history_keeps_contract_prices(postgres):
    owner = user(postgres)
    subscription = insert(postgres, "subscriptions", user_id=owner)
    reject(postgres, "uq_subscriptions_user_id", "subscriptions", user_id=owner)
    snapshot = {
        "external_id": uuid4(), "subscription_id": subscription,
        "effective_at": NOW, "source_sequence": 0,
    }
    reject(postgres, "ck_subscription_events_active_plan", "subscription_events",
           **snapshot, status="active")
    insert(postgres, "subscription_events", **snapshot, status="ended")
    snapshot["external_id"] = uuid4()
    reject(postgres, "uq_subscription_events_subscription_id", "subscription_events",
           **snapshot, status="ended")

    postgres.execute(postgresql.insert(TABLES["currencies"]).values(code="USD")
                     .on_conflict_do_nothing())
    plan = insert(postgres, "plans", code=uuid4().hex)
    first_price = insert(postgres, "plan_versions", plan_id=plan, currency="USD", name="Basic",
                         billing_months=1, price=0, effective_at=NOW)
    reject(postgres, "ck_plan_versions_billing_months", "plan_versions",
           plan_id=plan, currency="USD", name="Invalid", billing_months=0, price=10, effective_at=NOW)
    later = NOW.replace(month=2)
    new_price = insert(postgres, "plan_versions", plan_id=plan, currency="USD", name="Basic",
                       billing_months=1, price=10, effective_at=later)
    insert(postgres, "subscription_events", external_id=uuid4(), subscription_id=subscription,
           effective_at=NOW, source_sequence=1, status="active", plan_version_id=first_price)
    insert(postgres, "subscription_events", external_id=uuid4(), subscription_id=subscription,
           effective_at=later, source_sequence=0, status="active", plan_version_id=new_price)
    history = TABLES["subscription_events"]
    prices = TABLES["plan_versions"]
    statement = (
        sa.select(prices.c.price)
        .join(history, prices.c.id == history.c.plan_version_id)
        .where(history.c.subscription_id == subscription)
        .order_by(history.c.effective_at, history.c.source_sequence)
    )
    assert postgres.execute(statement).scalars().all() == [0, 10]


def test_payment_deduplication_amount_and_refund_target(postgres):
    subscription = insert(postgres, "subscriptions", user_id=user(postgres))
    for currency in ("USD", "EUR"):
        postgres.execute(postgresql.insert(TABLES["currencies"]).values(code=currency)
                         .on_conflict_do_nothing())
    payment = {
        "subscription_id": subscription, "provider": uuid4().hex, "currency": "USD",
        "external_id": "charge", "kind": "charge", "amount": 100, "occurred_at": NOW,
    }
    charge = insert(postgres, "payments", **payment)
    reject(postgres, "uq_payments_provider", "payments", **payment)
    reject(postgres, "ck_payments_amount", "payments",
           **(payment | {"external_id": "negative", "amount": -1}))
    payment.update(external_id="refund", kind="refund", refund_of_id=charge, amount=20)
    refund = insert(postgres, "payments", **payment)
    payment.update(external_id="invalid", refund_of_id=refund)
    reject(postgres, "fk_payments_original_charge", "payments", **payment)
    payment.update(currency="EUR", refund_of_id=charge)
    reject(postgres, "fk_payments_original_charge", "payments", **payment)


def test_experiment_assignment_is_unique_and_scoped(postgres):
    experiment = insert(postgres, "experiments", code=uuid4().hex, started_at=NOW)
    other = insert(postgres, "experiments", code=uuid4().hex, started_at=NOW)
    insert(postgres, "experiment_variants", experiment_id=experiment, code="a", is_control=True)
    reject(postgres, "uq_experiment_variants_control", "experiment_variants",
           experiment_id=experiment, code="b", is_control=True)
    insert(postgres, "experiment_variants", experiment_id=experiment, code="b", is_control=False)
    insert(postgres, "experiment_variants", experiment_id=other, code="c", is_control=False)
    assignment = {"experiment_id": experiment, "user_id": user(postgres), "assigned_at": NOW}
    reject(postgres, "fk_experiment_assignments_experiment_id_experiment_variants",
           "experiment_assignments", **assignment, variant_code="c")
    insert(postgres, "experiment_assignments", **assignment, variant_code="a")
    reject(postgres, "pk_experiment_assignments", "experiment_assignments",
           **assignment, variant_code="b")
