"""Daily bars from a CSV or Parquet file with a declared mapping (P2-I08; DATA §6.2)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Final

from qeq.core.errors import ProviderError
from qeq.data.model.bar_table import VALUES
from qeq.data.model.dataset import ProviderCapabilities
from qeq.data.model.rows import (
    DecodedBatch,
    DecodedRow,
    FileFormat,
    FileMapping,
    MappedColumn,
    RowProblem,
)
from qeq.data.providers.base import FetchRequest, FetchStep
from qeq.data.providers.tables import Records, raw_text, read_csv, read_parquet, unzip

__all__ = ["FileBarsAdapter", "decode_records", "exact"]

#: Digits with an optional sign and decimal point. No exponent, no thousands separator.
_NUMBER: Final = re.compile(r"[+-]?\d{1,28}(\.\d{1,18})?", re.ASCII)


class _RowError(Exception):
    """Why one record cannot be a row."""


def exact(text: str | None, factor: Decimal, column: str) -> Decimal | None:
    """The exact number in ``text``, in QEQ's unit; ``None`` for an empty cell."""
    if text is None or not text.strip():
        return None
    if not _NUMBER.fullmatch(text.strip()):
        raise _RowError(f"{column}: {text!r} is not a plain decimal number")
    return Decimal(text.strip()) * factor


def _day(text: str | None, form: str, column: str) -> date:
    if text is None:
        raise _RowError(f"{column}: no date")
    try:
        return datetime.strptime(text.strip(), form).date()  # noqa: DTZ007 - a plain date
    except ValueError:
        raise _RowError(f"{column}: {text!r} does not have the form {form}") from None


def check_header(header: Sequence[str], mapping: FileMapping) -> None:
    """Stop if the file has columns that nobody declared, or lacks one that is needed."""
    if len(set(header)) != len(header):
        raise ProviderError("a column name occurs twice", details={"reason": "duplicate_column"})
    wanted = {c.source for c in mapping.columns}
    unknown = sorted(set(header) - wanted - set(mapping.ignored))
    missing = sorted(wanted - set(header))
    if unknown or missing:
        raise ProviderError(
            f"the columns differ from {mapping.mapping_id}: unknown {unknown}, missing {missing}",
            details={"reason": "columns", "mapping": mapping.mapping_id},
        )


def decode_records(records: Records, mapping: FileMapping) -> DecodedBatch:
    """Apply ``mapping`` to each record."""
    check_header(records.header, mapping)
    where = {name: index for index, name in enumerate(records.header)}
    at = {c.target: (where[c.source], c) for c in mapping.columns}
    rows: list[DecodedRow] = []
    problems: list[RowProblem] = []
    for number, cells in enumerate(records.cells, start=1):
        raw = raw_text(records.header, cells)
        try:
            rows.append(_row(number, cells, raw, at, mapping, len(records.header)))
        except _RowError as error:
            problems.append(RowProblem(number, raw, str(error)))
    return DecodedBatch(len(records.cells), tuple(rows), tuple(problems))


def _row(
    number: int,
    cells: Sequence[str | None],
    raw: str,
    at: dict[str, tuple[int, MappedColumn]],
    mapping: FileMapping,
    width: int,
) -> DecodedRow:
    if len(cells) != width:
        raise _RowError(f"{len(cells)} cells instead of {width}")

    def text(target: str, fixed: str | None = None) -> str:
        found = cells[at[target][0]] if target in at else fixed
        if found is None or not found.strip():
            raise _RowError(f"{target}: empty")
        return found.strip()

    values: dict[str, Decimal | None] = dict.fromkeys(VALUES)
    for name in VALUES:
        if name in at:
            index, column = at[name]
            values[name] = exact(cells[index], column.factor, column.source)
    day, day_column = at["session_date"]
    isin = cells[at["isin"][0]] if "isin" in at else None
    return DecodedRow(
        record=number,
        code=text("code"),
        isin=isin.strip() if isin and isin.strip() else None,
        venue=text("venue", mapping.venue),
        session_date=_day(
            cells[day],
            "%Y-%m-%d" if mapping.format is FileFormat.PARQUET else mapping.date_format,
            day_column.source,
        ),
        currency=text("currency", mapping.currency),
        values=values,
        raw=raw,
    )


class FileBarsAdapter:
    """Implements :class:`~qeq.data.providers.base.ProviderAdapter` for files that the owner
    brings. What a column means is declared by the mapping, never guessed from its name."""

    def __init__(self, capabilities: ProviderCapabilities, mapping: FileMapping) -> None:
        self._capabilities = capabilities
        self.mapping = mapping

    @property
    def mapping_id(self) -> str:
        return self.mapping.mapping_id

    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    def plan(self, request: FetchRequest) -> Sequence[FetchStep]:
        return ()

    def decode(self, content: bytes) -> DecodedBatch:
        plain = unzip(content)
        if self.mapping.format is FileFormat.CSV:
            records = read_csv(
                plain, encoding=self.mapping.encoding, delimiter=self.mapping.delimiter
            )
        else:
            records = read_parquet(plain)
        return decode_records(records, self.mapping)
