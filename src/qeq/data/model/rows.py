"""What a decoder makes of a provider's file, and the mapping it uses (P2-I08; P2-D11).

A :class:`DecodedRow` still speaks the provider's language: its code for the security, its
date. Values are exact and in QEQ's units. A row that cannot be read becomes a
:class:`RowProblem`. Every record of the file is one or the other.
"""

from __future__ import annotations

import re
from collections.abc import Mapping as MappingType
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Final

from qeq.core.calendar import ExchangeRef
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail
from qeq.data.model.bar_table import VALUES
from qeq.data.model.knowledge import rule_id

__all__ = [
    "MAPPING_SCHEMA",
    "DecodedBatch",
    "DecodedRow",
    "FileFormat",
    "FileMapping",
    "MappedColumn",
    "RowProblem",
    "register_row_types",
]


class FileFormat(StrEnum):
    CSV = "csv"
    PARQUET = "parquet"


#: What a column can become, besides a value of the bar.
TEXT_TARGETS: Final = ("code", "isin", "session_date", "venue", "currency")
_ENCODINGS: Final = ("ascii", "utf-8", "cp1252")
_DATE_FORMAT: Final = re.compile(r"(%[YmdbBy]|[-/. ])+", re.ASCII)


@dataclass(frozen=True, slots=True)
class MappedColumn:
    """One column of the file and what it means."""

    source: str
    target: str
    #: One unit of the file is this many of QEQ's units (0.01 for paise, 1 for text).
    factor: Decimal

    def __post_init__(self) -> None:
        source: object = self.source
        if not isinstance(source, str) or not source:
            raise fail("mapping.source", "a column name", "invalid_source")
        if self.target not in (*TEXT_TARGETS, *VALUES):
            raise fail("mapping.target", "a field of a bar", "invalid_target")
        factor: object = self.factor
        if not isinstance(factor, Decimal) or not factor.is_finite() or factor <= 0:
            raise fail("mapping.factor", "a positive Decimal", "invalid_factor")
        if self.target in TEXT_TARGETS and factor != 1:
            raise fail("mapping.factor", "text has the factor 1", "invalid_factor")


@dataclass(frozen=True, slots=True)
class FileMapping:
    """How to read one layout of a file. A change is a new version under a new name."""

    mapping_id: str
    format: FileFormat
    columns: tuple[MappedColumn, ...]
    #: Columns that the file has and QEQ does not read. Any other column stops the import.
    ignored: tuple[str, ...]
    #: For every row, if the file has no such column.
    venue: str | None
    currency: str | None
    #: For a text column, in the notation of ``strptime``; digits, months and separators.
    date_format: str
    encoding: str
    delimiter: str

    def __post_init__(self) -> None:
        rule_id(self.mapping_id, "mapping.mapping_id")
        if not isinstance(self.format, FileFormat):
            raise fail("mapping.format", "a FileFormat", "invalid_format")
        sources = [*(c.source for c in self.columns), *self.ignored]
        targets = [c.target for c in self.columns]
        if len(set(sources)) != len(sources) or len(set(targets)) != len(targets):
            raise fail("mapping.columns", "each column and each target once", "not_unique")
        needed = {"code", "session_date", "open", "high", "low", "close", "volume"}
        if not needed <= set(targets):
            raise fail("mapping.columns", f"needs {sorted(needed)}", "missing_target")
        for name in ("venue", "currency"):
            if (getattr(self, name) is None) == (name not in targets):
                raise fail(f"mapping.{name}", "a column or one value, not both", "venue_currency")
        if self.venue is not None:
            ExchangeRef(self.venue)
        if not _DATE_FORMAT.fullmatch(self.date_format):
            raise fail("mapping.date_format", "a format such as %Y-%m-%d", "invalid_date_format")
        if self.encoding not in _ENCODINGS:
            raise fail("mapping.encoding", f"one of {_ENCODINGS}", "invalid_encoding")
        if len(self.delimiter) != 1 or self.delimiter in '"\r\n':
            raise fail("mapping.delimiter", "one character", "invalid_delimiter")


@dataclass(frozen=True, slots=True)
class DecodedRow:
    #: Number of the record in the file; the header is not counted.
    record: int
    code: str
    isin: str | None
    venue: str
    session_date: date
    currency: str
    values: MappingType[str, Decimal | None]
    #: The record as text, for the rejection list.
    raw: str


@dataclass(frozen=True, slots=True)
class RowProblem:
    record: int
    raw: str
    reason: str


@dataclass(frozen=True, slots=True)
class DecodedBatch:
    """Every record of a file: ``records == len(rows) + len(problems)``."""

    records: int
    rows: tuple[DecodedRow, ...]
    problems: tuple[RowProblem, ...]

    def __post_init__(self) -> None:
        numbers = sorted([r.record for r in self.rows] + [p.record for p in self.problems])
        if numbers != list(range(1, self.records + 1)):
            raise fail("decoded", "every record is a row or a problem, once", "lost_record")


MAPPING_SCHEMA: Final = "qeq.data.file_mapping"


def register_row_types(registry: SchemaRegistry) -> None:
    register_record(registry, MAPPING_SCHEMA, 1, FileMapping)
