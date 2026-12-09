"""Normalize wire types while preserving rejected rows verbatim."""

import json
from datetime import date, datetime, timezone
from decimal import Decimal, DecimalException
from uuid import UUID

import pyarrow as pa
from psycopg.types.json import Jsonb
from sqlalchemy import String, Uuid

from database.models import Base
from synthetic.export import SCHEMAS


class InvalidRow(ValueError):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


def json_payload(row):
    try:
        encoded = json.dumps(row, default=str, allow_nan=False)
    except ValueError:
        return Jsonb({"raw": ascii(row)})
    if "\\u0000" in encoded:
        return Jsonb({"raw": ascii(row)})
    return Jsonb(json.loads(encoded))


def normalize(name, row):
    schema = SCHEMAS[name]
    if row.keys() != set(schema.names):
        raise InvalidRow("ROW_STRUCTURE", "Row width does not match the header.")
    output = []
    table = Base.metadata.tables.get(name)
    for field in schema:
        value = row[field.name]
        if value is None or value == "":
            if not field.nullable:
                raise InvalidRow("MISSING_REQUIRED", f"Missing required field {field.name}.")
            output.append(None)
            continue
        try:
            value = normalize_value(field, value)
            if table is not None:
                kind = table.c[field.name].type
                if isinstance(kind, String) and kind.length and len(value) > kind.length:
                    raise ValueError("Text is too long.")
                if isinstance(kind, Uuid):
                    value = UUID(value)
            output.append(value)
        except (DecimalException, OverflowError, TypeError, ValueError) as error:
            code = "INVALID_MONEY" if pa.types.is_decimal(field.type) else "INVALID_TYPE"
            if pa.types.is_timestamp(field.type) or pa.types.is_date(field.type):
                code = "INVALID_DATE"
            raise InvalidRow(code, f"Invalid value in {field.name}: {error}") from error
    return output


def normalize_value(field, value):
    kind = field.type
    if pa.types.is_boolean(kind):
        if isinstance(value, bool):
            return value
        if value not in ("true", "false"):
            raise ValueError("Expected true or false.")
        return value == "true"
    if pa.types.is_integer(kind):
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError("Expected an integer.")
        number = int(value)
        if not -(2 ** (kind.bit_width - 1)) <= number < 2 ** (kind.bit_width - 1):
            raise ValueError("Integer outside target range.")
        return number
    if pa.types.is_decimal(kind):
        if isinstance(value, (float, bool)):
            raise ValueError("Expected a decimal value.")
        number = Decimal(value)
        if not number.is_finite() or abs(number) >= Decimal(10) ** (kind.precision - kind.scale):
            raise ValueError("Amount outside target range.")
        if number != number.quantize(Decimal(1).scaleb(-kind.scale)):
            raise ValueError("Amount exceeds target scale.")
        return number
    if pa.types.is_timestamp(kind):
        timestamp = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        if timestamp.utcoffset() is None:
            raise ValueError("Timestamp requires a timezone offset.")
        return timestamp.astimezone(timezone.utc)
    if pa.types.is_date(kind):
        return value if type(value) is date else date.fromisoformat(value)
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("Expected text without NUL characters.")
    if field.name == "attempt_id":
        return UUID(value)
    if field.name == "properties":
        properties = json.loads(value)
        if not isinstance(properties, dict):
            raise ValueError("Properties must be a JSON object.")
        # Reject non-standard JSON constants and PostgreSQL-incompatible NUL characters.
        encoded = json.dumps(properties, allow_nan=False)
        if "\\u0000" in encoded:
            raise ValueError("JSON contains a NUL character.")
        return Jsonb(properties)
    return value
