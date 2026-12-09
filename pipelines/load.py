"""Insert validated rows and persist quality decisions in the same transaction."""

from psycopg.types.json import Jsonb

from pipelines.staging import destination
from pipelines.validation import validate_refunds
from synthetic.export import SCHEMAS


def insert(conn, name, condition="true"):
    fields = ", ".join(SCHEMAS[name].names)
    if name == "signup_attempts":
        fields = fields.replace("experiment_code", "experiment_id")
    return conn.execute(f"""INSERT INTO {destination(name)} ({fields})
        SELECT {fields} FROM incoming WHERE issue IS NULL AND ({condition})""").rowcount


def mark_late_periods(conn, run, stop):
    conn.execute("""INSERT INTO etl.affected_periods (run_id,grain,period_start,late_events)
        SELECT %s, grain, date_trunc(grain, occurred_at)::date, count(*)
        FROM incoming CROSS JOIN (VALUES ('day'),('week'),('month')) AS g(grain)
        WHERE issue IS NULL AND (recorded_at>= %s OR recorded_at-occurred_at>=interval '24 hours')
        GROUP BY grain,date_trunc(grain,occurred_at)::date""", (run, stop))


def quarantine_rows(conn, run, source, name):
    conn.execute("""INSERT INTO etl.quarantine (run_id,table_name,row_number,source_file,code,reason,payload)
        SELECT %s,%s,ordinal,%s,issue,reason,to_jsonb(s)-'ordinal'-'issue'-'reason'
        FROM incoming s WHERE issue IS NOT NULL AND issue<>'DUPLICATE_EXACT'""",
                 (run, name, source.files[name]["path"]))


def persist_quality(conn, run, name, read, loaded):
    codes = dict(conn.execute("""SELECT code,count(*) FROM etl.quarantine
        WHERE run_id=%s AND table_name=%s GROUP BY code""", (run, name)).fetchall())
    rejected = sum(codes.values())
    skipped = conn.execute("SELECT count(*) FROM incoming WHERE issue='DUPLICATE_EXACT'").fetchone()[0]
    if skipped:
        codes["DUPLICATE_EXACT"] = skipped
    conn.execute("""INSERT INTO etl.quality
        (run_id,table_name,read_count,accepted,rejected,skipped,loaded,codes)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                 (run, name, read, loaded, rejected, skipped, loaded, Jsonb(codes)))
    return {"read": read, "accepted": loaded, "rejected": rejected, "skipped": skipped,
            "loaded": loaded, "codes": codes}


def load(conn, run, source, name):
    if name == "payments":
        loaded = insert(conn, name, "kind='charge'")
        validate_refunds(conn)
        return loaded + insert(conn, name, "kind='refund'")
    loaded = insert(conn, name)
    if name == "events":
        mark_late_periods(conn, run, source.stop)
    return loaded
