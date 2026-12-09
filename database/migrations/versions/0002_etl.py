"""Add ingestion metadata and pre-registration experiment observations."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    for statement in (
        "CREATE SCHEMA etl",
        """CREATE TABLE etl.sources (
            fingerprint text PRIMARY KEY CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
            manifest jsonb NOT NULL CHECK (jsonb_typeof(manifest) = 'object'),
            input_format text NOT NULL CHECK (input_format IN ('csv', 'parquet')),
            registered_at timestamptz NOT NULL DEFAULT now()
        )""",
        """CREATE TABLE etl.runs (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source_id text NOT NULL REFERENCES etl.sources,
            source_path text NOT NULL,
            status text NOT NULL CHECK (status IN ('running','succeeded','failed','interrupted','replayed')),
            started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            finished_at timestamptz,
            replay_of bigint REFERENCES etl.runs,
            timings jsonb NOT NULL DEFAULT '{}',
            error text,
            CHECK ((status = 'running') = (finished_at IS NULL)),
            CHECK ((status = 'replayed') = (replay_of IS NOT NULL))
        )""",
        """CREATE UNIQUE INDEX uq_etl_source_success ON etl.runs(source_id)
           WHERE status = 'succeeded'""",
        """CREATE TABLE etl.quality (
            run_id bigint NOT NULL REFERENCES etl.runs,
            table_name text NOT NULL,
            read_count bigint NOT NULL CHECK (read_count >= 0),
            accepted bigint NOT NULL CHECK (accepted >= 0),
            rejected bigint NOT NULL CHECK (rejected >= 0),
            skipped bigint NOT NULL CHECK (skipped >= 0),
            loaded bigint NOT NULL CHECK (loaded >= 0),
            codes jsonb NOT NULL,
            PRIMARY KEY (run_id, table_name),
            CHECK (read_count = accepted + rejected + skipped AND accepted = loaded)
        )""",
        """CREATE TABLE etl.quarantine (
            run_id bigint NOT NULL REFERENCES etl.runs,
            table_name text NOT NULL,
            row_number bigint NOT NULL CHECK (row_number > 0),
            source_file text NOT NULL,
            code text NOT NULL,
            reason text NOT NULL,
            payload jsonb NOT NULL,
            PRIMARY KEY (run_id, table_name, row_number)
        )""",
        """CREATE TABLE etl.affected_periods (
            run_id bigint NOT NULL REFERENCES etl.runs,
            grain text NOT NULL CHECK (grain IN ('day','week','month')),
            period_start date NOT NULL,
            late_events bigint NOT NULL CHECK (late_events > 0),
            PRIMARY KEY (run_id, grain, period_start)
        )""",
        """CREATE TABLE etl.signup_attempts (
            attempt_id uuid PRIMARY KEY,
            occurred_at timestamptz NOT NULL,
            experiment_id bigint NOT NULL,
            variant_code varchar(64) NOT NULL,
            completed boolean NOT NULL,
            user_id bigint UNIQUE REFERENCES public.users,
            FOREIGN KEY (experiment_id, variant_code)
                REFERENCES public.experiment_variants(experiment_id, code),
            FOREIGN KEY (experiment_id, user_id)
                REFERENCES public.experiment_assignments(experiment_id, user_id),
            CHECK (completed = (user_id IS NOT NULL))
        )""",
        """CREATE INDEX ix_signup_attempts_experiment_time
           ON etl.signup_attempts(experiment_id, occurred_at, variant_code)""",
    ):
        op.execute(statement)


def downgrade():
    for table in ("signup_attempts", "affected_periods", "quarantine", "quality", "runs", "sources"):
        op.execute(f"DROP TABLE etl.{table}")
    op.execute("DROP SCHEMA etl")
