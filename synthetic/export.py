import hashlib
import json
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from database.models import Base
from synthetic.config import GENERATOR_VERSION, REVISION


def arrow_type(column):
    kind = column.type
    if isinstance(kind, sa.SmallInteger):
        return pa.int16()
    if isinstance(kind, sa.BigInteger):
        return pa.int64()
    if isinstance(kind, sa.Numeric):
        return pa.decimal128(kind.precision, kind.scale)
    if isinstance(kind, sa.TIMESTAMP):
        return pa.timestamp("us", tz="UTC")
    if isinstance(kind, sa.Date):
        return pa.date32()
    if isinstance(kind, sa.Boolean):
        return pa.bool_()
    if isinstance(kind, (sa.String, sa.Uuid, JSONB)):
        return pa.string()
    raise TypeError(f"Unsupported export type for {column}: {kind}")


TABLE_SCHEMAS = {
    table.name: pa.schema([
        pa.field(column.name, arrow_type(column), nullable=column.nullable)
        for column in table.columns if column.computed is None
    ])
    for table in Base.metadata.sorted_tables
}
SOURCE_SCHEMAS = {
    "signup_attempts": pa.schema([
        pa.field("attempt_id", pa.string(), nullable=False),
        pa.field("occurred_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("experiment_code", pa.string(), nullable=False),
        pa.field("variant_code", pa.string(), nullable=False),
        pa.field("completed", pa.bool_(), nullable=False),
        pa.field("user_id", pa.int64()),
    ])
}
SCHEMAS = TABLE_SCHEMAS | SOURCE_SCHEMAS


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


class Defects:
    def __init__(self, stop, limit=1):
        self.stop = stop
        self.limit = limit
        self.counts = Counter(dict.fromkeys([
            "duplicate_event", "missing_value", "unknown_id", "invalid_date",
            "late_event", "invalid_amount", "excess_refund",
        ], 0))
        self.event_number = 0

    def apply(self, table, row):
        if table == "events":
            self.event_number += 1
            position = (self.event_number - 1) % 5 + 1
            if self.event_number > 5 * self.limit:
                return (row,)
            if position == 1:
                self.counts["duplicate_event"] += 1
                return row, row
            changes = {
                2: ("missing_value", "event_type", None),
                3: ("unknown_id", "user_id", -1),
                4: ("invalid_date", "occurred_at", self.stop + timedelta(days=1)),
                5: ("late_event", "recorded_at", self.stop + timedelta(days=3)),
            }
            if position in changes:
                label, field, value = changes[position]
                self.counts[label] += 1
                return (row | {field: value},)

        if table == "payments" and row["kind"] == "charge":
            first_refund_at = row["occurred_at"] + timedelta(microseconds=1)
            last_refund_at = first_refund_at + timedelta(microseconds=1)
            if (self.counts["excess_refund"] < self.limit and last_refund_at < self.stop
                    and self.counts["excess_refund"] <= self.counts["invalid_amount"]):
                first_id = 2 * self.counts["excess_refund"] + 1
                self.counts["excess_refund"] += 1
                refunds = tuple(
                    row | {
                        "id": -index, "external_id": f"dirty-excess-refund-{index}", "kind": "refund",
                        "refund_of_id": row["id"], "amount": (row["amount"] * Decimal("0.60")).quantize(
                            Decimal("0.01")
                        ), "occurred_at": when, "recorded_at": max(row["recorded_at"], when),
                    }
                    for index, when in enumerate((first_refund_at, last_refund_at), first_id)
                )
                return (row, *refunds)
            if self.counts["invalid_amount"] < self.limit:
                self.counts["invalid_amount"] += 1
                return (row | {"amount": -row["amount"]},)
        return (row,)


class DatasetWriter:
    def __init__(self, path, formats, batch_size, defects=None):
        self.path = Path(path)
        self.path.mkdir()
        (self.path / "sources").mkdir()
        self.formats = formats
        self.batch_size = batch_size
        self.defects = defects
        self.buffers = {name: [] for name in SCHEMAS}
        self.writers = {}
        self.rows = dict.fromkeys(SCHEMAS, 0)

    def file(self, name, extension):
        directory = self.path / "sources" if name in SOURCE_SCHEMAS else self.path
        return directory / f"{name}.{extension}"

    def emit(self, name, row):
        buffer = self.buffers[name]
        buffer.extend(self.defects.apply(name, row) if self.defects else (row,))
        if len(buffer) >= self.batch_size:
            self.flush(name)

    def flush(self, name):
        schema = SCHEMAS[name]
        if self.defects:
            schema = pa.schema([field.with_nullable(True) for field in schema])
        rows = self.buffers[name]
        expected_fields = set(schema.names)
        for row in rows:
            if row.keys() != expected_fields:
                raise ValueError(f"Invalid {name} columns: {row.keys() ^ expected_fields}")
        batch = pa.Table.from_pylist(rows, schema=schema)
        for field, column in zip(schema, batch.columns):
            if not field.nullable and column.null_count:
                raise ValueError(f"Required field is null: {name}.{field.name}")
        for extension in self.formats:
            key = name, extension
            export_batch = batch
            if extension == "csv":
                # Format UTC offsets without relying on Arrow's external timezone database on Windows.
                for index, field in enumerate(schema):
                    if pa.types.is_timestamp(field.type):
                        naive_utc = batch.column(index).cast(pa.timestamp("us"))
                        values = naive_utc.cast(pa.string())
                        values = pc.replace_substring(values, " ", "T")
                        values = pc.replace_substring_regex(values, r"\.000000$", "")
                        values = pc.binary_join_element_wise(values, "+00:00", "")
                        export_batch = export_batch.set_column(index, field.with_type(pa.string()), values)
            if key not in self.writers:
                factory = csv.CSVWriter if extension == "csv" else pq.ParquetWriter
                self.writers[key] = factory(str(self.file(*key)), export_batch.schema)
            self.writers[key].write_table(export_batch)
        self.rows[name] += len(rows)
        rows.clear()

    def finish(self, config):
        for name, buffer in self.buffers.items():
            if buffer or not self.rows[name]:
                self.flush(name)
        self.close()
        files = []
        for name in SCHEMAS:
            for extension in self.formats:
                path = self.file(name, extension)
                with path.open("rb") as stream:
                    checksum = hashlib.file_digest(stream, "sha256").hexdigest()
                files.append({
                    "path": path.relative_to(self.path).as_posix(), "rows": self.rows[name],
                    "bytes": path.stat().st_size, "sha256": checksum,
                })
        manifest = {
            "schema_revision": REVISION,
            "generator_version": GENERATOR_VERSION,
            "dependencies": {"numpy": np.__version__, "pyarrow": pa.__version__, "sqlalchemy": sa.__version__},
            "parameters": {
                "size": config.size, "seed": config.seed, "start": config.start.isoformat(),
                "end": config.end.isoformat(), "format": list(self.formats), "batch_size": config.batch_size,
                **({"defect_count": self.defects.limit} if self.defects and self.defects.limit != 1 else {}),
            },
            "mode": "dirty" if self.defects else "clean",
            "rows": {name: self.rows[name] for name in TABLE_SCHEMAS},
            "source_rows": {name: self.rows[name] for name in SOURCE_SCHEMAS},
            "defects": dict(self.defects.counts) if self.defects else {},
            "files": files,
        }
        write_json(self.path / "manifest.json", manifest)
        return manifest

    def close(self):
        for writer in self.writers.values():
            writer.close()
        self.writers.clear()
