"""Bounded extraction and COPY into one transaction-local table at a time."""

from time import perf_counter

from pipelines.transform import InvalidRow, json_payload, normalize
from synthetic.export import SCHEMAS


def destination(name):
    return "etl.signup_attempts" if name == "signup_attempts" else f"public.{name}"


def stage(conn, run, source, name, batch_size, timings):
    start = perf_counter()
    fields = SCHEMAS[name].names
    target = destination(name)
    # Names come only from the model metadata and the fixed sidecar schema.
    clean_fields = [field for field in fields if field != "experiment_code"]
    conn.execute(f"CREATE TEMP TABLE incoming ON COMMIT DROP AS "
                 f"SELECT {', '.join(clean_fields)} FROM {target} WHERE false")
    extra = ", ADD COLUMN experiment_code text, ADD COLUMN experiment_id bigint" if name == "signup_attempts" else ""
    conn.execute("ALTER TABLE incoming ADD COLUMN ordinal bigint, ADD COLUMN issue text, "
                 "ADD COLUMN reason text" + extra)
    timings["staging"] += perf_counter() - start
    batches = iter(source.batches(name, batch_size))
    read = 0
    while True:
        start = perf_counter()
        batch = next(batches, None)
        timings["extract"] += perf_counter() - start
        if batch is None:
            break
        read += len(batch)
        accepted, rejected = [], []
        start = perf_counter()
        for ordinal, row in batch:
            try:
                accepted.append([ordinal, *normalize(name, row)])
            except InvalidRow as error:
                rejected.append((run, name, ordinal, source.files[name]["path"],
                                 error.code, str(error), json_payload(row)))
        timings["transform"] += perf_counter() - start
        start = perf_counter()
        if accepted:
            with conn.cursor().copy(f"COPY incoming (ordinal, {', '.join(fields)}) FROM STDIN") as copy:
                for row in accepted:
                    copy.write_row(row)
        timings["staging"] += perf_counter() - start
        if rejected:
            start = perf_counter()
            with conn.cursor().copy("""COPY etl.quarantine
                (run_id, table_name, row_number, source_file, code, reason, payload) FROM STDIN""") as copy:
                for row in rejected:
                    copy.write_row(row)
            timings["quarantine"] += perf_counter() - start
    if read != source.files[name]["rows"]:
        raise ValueError(f"Unexpected record count for {name}: {read}.")
    start = perf_counter()
    conn.execute("ANALYZE incoming")
    timings["staging"] += perf_counter() - start
    return read
