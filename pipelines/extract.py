"""Verify a source manifest and stream records with stable row ordinals."""

import csv
import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from synthetic.config import REVISION
from synthetic.export import SCHEMAS


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Source:
    def __init__(self, path, file_format):
        self.path = Path(path).resolve()
        self.format = file_format
        if file_format not in ("csv", "parquet"):
            raise ValueError("Choose csv or parquet.")
        self.manifest = json.loads((self.path / "manifest.json").read_text(encoding="utf-8"))
        if self.manifest["schema_revision"] != REVISION:
            raise ValueError("Unsupported source schema revision.")
        parameters = self.manifest["parameters"]
        self.start = datetime.combine(date.fromisoformat(parameters["start"]), time.min, timezone.utc)
        self.stop = datetime.combine(
            date.fromisoformat(parameters["end"]) + timedelta(days=1), time.min, timezone.utc
        )
        if self.start >= self.stop:
            raise ValueError("Invalid source observation period.")
        self.files = {}
        expected = self.manifest["rows"] | self.manifest["source_rows"]
        if set(expected) != set(SCHEMAS):
            raise ValueError("Unexpected manifest table set.")
        for name in SCHEMAS:
            relative = f"sources/{name}" if name == "signup_attempts" else name
            relative += f".{file_format}"
            entries = [entry for entry in self.manifest["files"] if entry["path"] == relative]
            if len(entries) != 1 or entries[0]["rows"] != expected[name]:
                raise ValueError(f"Missing or inconsistent manifest entry: {relative}")
            entry = entries[0]
            if not isinstance(entry["rows"], int) or entry["rows"] < 0:
                raise ValueError(f"Invalid row count: {relative}")
            self.files[name] = entry
        identity = {
            "revision": REVISION, "format": file_format,
            "start": parameters["start"], "end": parameters["end"],
            "files": [(entry["path"], entry["sha256"], entry["rows"]) for entry in self.files.values()],
        }
        self.fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    def verify(self, name):
        entry = self.files[name]
        path = self.path / entry["path"]
        if path.stat().st_size != entry["bytes"] or digest(path) != entry["sha256"]:
            raise ValueError(f"Checksum or size mismatch: {entry['path']}")

    def verify_all(self):
        for name in self.files:
            self.verify(name)

    def batches(self, name, size):
        path = self.path / self.files[name]["path"]
        fields = SCHEMAS[name].names
        if self.format == "csv":
            yield from csv_batches(path, fields, size)
        else:
            file = pq.ParquetFile(path)
            validate_fields(path, file.schema_arrow.names, fields)
            ordinal = 0
            for batch in file.iter_batches(batch_size=size, columns=fields):
                timestamps = []
                for index, field in enumerate(batch.schema):
                    if pa.types.is_timestamp(field.type) and field.type.tz:
                        naive = pa.timestamp("us")
                        batch = batch.set_column(index, field.with_type(naive), batch.column(index).cast(naive))
                        timestamps.append(field.name)
                rows = batch.to_pylist()
                for row in rows:
                    for field in timestamps:
                        if row[field] is not None:
                            row[field] = row[field].replace(tzinfo=timezone.utc)
                yield [(ordinal + index, row) for index, row in enumerate(rows, 1)]
                ordinal += len(rows)


def validate_fields(path, actual, expected):
    if len(actual) != len(expected) or set(actual) != set(expected):
        raise ValueError(f"Invalid columns in {path.name}: {actual}")


def csv_batches(path, fields, size):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        validate_fields(path, header, fields)
        batch = []
        for ordinal, values in enumerate(reader, 1):
            row = (dict(zip(header, values)) if len(values) == len(header) else {"_values": values})
            batch.append((ordinal, row))
            if len(batch) == size:
                yield batch
                batch = []
        if batch:
            yield batch
