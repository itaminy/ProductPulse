"""Run identity, replay detection and persistent lifecycle state."""

from psycopg.types.json import Jsonb


LOCK_KEY = 613351603918404


def acquire(conn):
    if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
        raise RuntimeError("Another ProductPulse import is running.")
    conn.execute("""UPDATE etl.runs SET status='interrupted',finished_at=clock_timestamp(),
        error='Previous runner disconnected without committing.'
        WHERE status='running'""")


def begin(conn, source):
    conn.execute("""INSERT INTO etl.sources(fingerprint,manifest,input_format)
        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
                 (source.fingerprint, Jsonb(source.manifest), source.format))
    previous = conn.execute("""SELECT id FROM etl.runs WHERE source_id=%s AND status='succeeded'""",
                            (source.fingerprint,)).fetchone()
    run = conn.execute("""INSERT INTO etl.runs(source_id,source_path,status)
        VALUES (%s,%s,'running') RETURNING id""", (source.fingerprint, str(source.path))).fetchone()[0]
    return run, previous[0] if previous else None


def finish(conn, run, status, timings, *, error=None, replay_of=None):
    conn.execute("""UPDATE etl.runs SET status=%s,timings=%s,error=%s,replay_of=%s,
        finished_at=clock_timestamp() WHERE id=%s""",
                 (status, Jsonb({key: round(value, 6) for key, value in timings.items()}),
                  error, replay_of, run))
