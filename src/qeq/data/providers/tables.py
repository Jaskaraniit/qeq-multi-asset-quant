"""Records of CSV and Parquet files as text (P2-I08).

No number passes through a binary float. A Parquet file with a float column is refused:
its exact values are lost already.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Final

import pyarrow as pa
import pyarrow.parquet as pq

from qeq.core.errors import ProviderError

__all__ = ["Records", "raw_text", "read_csv", "read_parquet", "unzip"]

MAX_UNPACKED: Final = 512 * 1024 * 1024
MAX_RATIO: Final = 200
MAX_FIELD: Final = 1 << 16


@dataclass(frozen=True, slots=True)
class Records:
    header: tuple[str, ...]
    #: The cells of each record. A record can have another number of cells than the header.
    cells: tuple[tuple[str | None, ...], ...]


def _bad(message: str, reason: str) -> ProviderError:
    return ProviderError(message, details={"reason": reason})


def raw_text(header: Sequence[str], cells: Sequence[str | None]) -> str:
    """A record as JSON: by column name, or as a list if the lengths differ."""
    if len(header) == len(cells):
        return json.dumps(dict(zip(header, cells, strict=True)), ensure_ascii=False)
    return json.dumps(list(cells), ensure_ascii=False)


def unzip(content: bytes) -> bytes:
    """The single file inside a zip archive, or ``content`` itself if it is no archive."""
    if not content.startswith(b"PK\x03\x04"):
        return content
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].is_dir():
                raise _bad("the archive must hold exactly one file", "zip_members")
            size = members[0].file_size
            if size > MAX_UNPACKED or size > MAX_RATIO * max(len(content), 1):
                raise _bad("the archive unpacks to too much data", "zip_size")
            with archive.open(members[0]) as file:
                unpacked = file.read(size + 1)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as error:
        raise _bad(f"the archive cannot be read: {error}", "zip_broken") from None
    if len(unpacked) != size:
        raise _bad("the archive holds more than it declares", "zip_size")
    if unpacked.startswith(b"PK\x03\x04"):
        raise _bad("an archive inside an archive is not read", "zip_nested")
    return unpacked


def read_csv(content: bytes, *, encoding: str, delimiter: str) -> Records:
    try:
        text = content.decode("utf-8-sig" if encoding == "utf-8" else encoding)
    except UnicodeDecodeError as error:
        raise _bad(f"the file is not {encoding} (byte {error.start})", "encoding") from None
    if "\x00" in text:
        raise _bad("the file holds a NUL character", "nul")
    old = csv.field_size_limit(MAX_FIELD)
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        lines = [tuple(line) for line in reader if line]  # an empty line is no record
    except csv.Error as error:
        raise _bad(f"the file is not valid CSV: {error}", "csv") from None
    finally:
        csv.field_size_limit(old)
    if not lines:
        raise _bad("the file is empty", "empty")
    return Records(tuple(name.strip() for name in lines[0]), tuple(lines[1:]))


def _cell(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def read_parquet(content: bytes) -> Records:
    try:
        table: Any = pq.read_table(io.BytesIO(content), partitioning=None)
    except (pa.ArrowInvalid, OSError):
        raise _bad("the file is not readable Parquet", "parquet") from None
    allowed = (
        pa.types.is_string,
        pa.types.is_large_string,
        pa.types.is_integer,
        pa.types.is_decimal,
        pa.types.is_date32,
        pa.types.is_null,
    )
    for field in table.schema:
        if not any(check(field.type) for check in allowed):
            raise _bad(
                f"column {field.name!r} has the type {field.type}, which is not exact text, "
                "integer, decimal or date",
                "column_type",
            )
    columns = [[_cell(v) for v in column.to_pylist()] for column in table.columns]
    return Records(tuple(table.schema.names), tuple(zip(*columns, strict=True)))
