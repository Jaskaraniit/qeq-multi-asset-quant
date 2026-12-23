"""Small files of facts in a layout of QEQ's own (P2-I11).

Corporate actions, universe memberships, fixings and rates come as CSV files whose columns
QEQ fixes. A provider's own layout is brought into this form outside QEQ, or by an adapter.
Column names and their meaning are part of the layout's version.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Final

from qeq.core.errors import ProviderError
from qeq.data.calendars import VersionedCalendar
from qeq.data.ingest.normalise import Resolver
from qeq.data.model.quality import Finding
from qeq.data.model.rows import RowProblem
from qeq.data.providers.tables import raw_text, read_csv

__all__ = [
    "Counts",
    "FactArrival",
    "FileRecord",
    "Layout",
    "RefusedError",
    "read_records",
]

_NUMBER: Final = re.compile(r"-?\d{1,28}(\.\d{1,18})?", re.ASCII)
_INTEGER: Final = re.compile(r"\d{1,18}", re.ASCII)
_DAY: Final = re.compile(r"\d{4}-\d\d-\d\d", re.ASCII)


class RefusedError(Exception):
    """Why a record cannot be stored."""

    def __init__(self, reason: str, rule: str = "V01/1") -> None:
        super().__init__(reason)
        self.finding = Finding(rule, reason)


@dataclass(frozen=True, slots=True)
class Layout:
    """Name, version and columns of a file. Every column must be there; cells may be empty."""

    layout_id: str
    columns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FileRecord:
    """One record. An empty cell is ``None``; each method names the column it could not read."""

    record: int
    raw: str
    cells: Mapping[str, str | None]

    def find_text(self, name: str) -> str | None:
        return self.cells[name]

    def text(self, name: str) -> str:
        return _needed(self.find_text(name), name)

    def find_day(self, name: str) -> date | None:
        text = self.cells[name]
        if text is None:
            return None
        try:
            if _DAY.fullmatch(text):
                return date.fromisoformat(text)
        except ValueError:
            pass
        raise RefusedError(f"{name}: {text!r} is not a date such as 2024-03-01")

    def day(self, name: str) -> date:
        return _needed(self.find_day(name), name)

    def find_number(self, name: str) -> Decimal | None:
        text = self.cells[name]
        if text is None:
            return None
        if not _NUMBER.fullmatch(text):
            raise RefusedError(f"{name}: {text!r} is not a plain decimal number")
        return Decimal(text)

    def number(self, name: str) -> Decimal:
        return _needed(self.find_number(name), name)

    def find_integer(self, name: str) -> int | None:
        text = self.cells[name]
        if text is None:
            return None
        if not _INTEGER.fullmatch(text):
            raise RefusedError(f"{name}: {text!r} is not a whole number")
        return int(text)

    def flag(self, name: str) -> bool:
        """``yes`` or ``no``; empty means ``no``."""
        text = self.cells[name]
        if text not in (None, "yes", "no"):
            raise RefusedError(f"{name}: {text!r} is neither yes nor no")
        return text == "yes"

    def find_member[E: StrEnum](self, name: str, enum: type[E]) -> E | None:
        text = self.cells[name]
        if text is None:
            return None
        try:
            return enum(text)
        except ValueError:
            raise RefusedError(f"{name}: {text!r} is not known") from None

    def member[E: StrEnum](self, name: str, enum: type[E]) -> E:
        return _needed(self.find_member(name, enum), name)


def _needed[T](found: T | None, name: str) -> T:
    if found is None:
        raise RefusedError(f"no value for {name}")
    return found


@dataclass(frozen=True, slots=True)
class FactArrival:
    """The circumstances of one batch of facts."""

    batch_id: str
    dataset_id: str
    received_at: datetime
    calendars: Mapping[str, VersionedCalendar]
    resolver: Resolver


@dataclass(slots=True)
class Counts:
    first: int = 0
    changed: int = 0
    #: Taken back: a cancelled action, a removed member.
    withdrawn: int = 0
    unchanged: int = 0


def read_records(
    contents: Sequence[bytes], layout: Layout
) -> tuple[list[FileRecord], list[RowProblem]]:
    """Every record of the files, numbered through all of them. ``ProviderError`` if a file
    does not have the columns of ``layout``."""
    found: list[FileRecord] = []
    problems: list[RowProblem] = []
    number = 0
    for content in contents:
        table = read_csv(content, encoding="utf-8", delimiter=",")
        if sorted(table.header) != sorted(layout.columns):
            raise ProviderError(
                f"the columns differ from {layout.layout_id}: found {sorted(table.header)}",
                details={"reason": "columns", "layout": layout.layout_id},
            )
        for cells in table.cells:
            number += 1
            raw = raw_text(table.header, cells)
            if len(cells) != len(table.header):
                reason = f"{len(cells)} cells instead of {len(table.header)}"
                problems.append(RowProblem(number, raw, reason))
                continue
            texts = {
                name: (cell or "").strip() or None
                for name, cell in zip(table.header, cells, strict=True)
            }
            found.append(FileRecord(number, raw, texts))
    return found, problems
