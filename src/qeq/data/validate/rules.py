"""The blocking rules V01 to V05 (P2-I09; DATA §7).

A rule looks at rows and names those that break it, with a reason. It never fills, clips,
swaps or drops a value. A change of what a rule accepts is a new version of the rule and of
the rule set.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Final

from qeq.core.errors import NotFoundError
from qeq.core.ids import ListingId
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.model.bar_table import PRICES
from qeq.data.model.quality import Severity

__all__ = ["BLOCKING", "Candidate", "Context", "Rule", "RuleSet", "Scope"]


class Scope(StrEnum):
    #: A failure sets the whole file aside.
    FILE = "file"
    #: A failure rejects the row.
    ROW = "row"


@dataclass(frozen=True, slots=True)
class Candidate:
    """A row whose listing is known, before it is accepted."""

    record: int
    raw: str
    listing_id: ListingId
    venue: str
    day: date
    currency: str
    values: Mapping[str, Decimal | None]


@dataclass(frozen=True, slots=True)
class Context:
    """What rules may look at besides the rows."""

    calendars: Mapping[str, VersionedCalendar]
    #: Venues of the dataset's declaration.
    venues: tuple[str, ...]
    #: The only session date the file may hold, if the caller expects one.
    expected_day: date | None = None
    #: When the file arrived: a session that had not closed by then cannot have a bar.
    received_at: datetime | None = None


#: Yields ``(record, reason)``; the record is ``None`` for a file-scope failure.
type Check = Callable[[Sequence[Candidate], Context], Iterator[tuple[int | None, str]]]


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    version: int
    scope: Scope
    severity: Severity
    check: Check

    @property
    def name(self) -> str:
        return f"{self.rule_id}/{self.version}"


@dataclass(frozen=True, slots=True)
class RuleSet:
    """A fixed list of rule versions under one name."""

    name: str
    rules: tuple[Rule, ...]


def _expected(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    day = context.expected_day
    others = sorted({row.day for row in rows if day is not None and row.day != day})
    if others and day is not None:
        yield None, f"expected only {day.isoformat()}, found {others[0].isoformat()}"


def _venue(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    others = sorted({row.venue for row in rows} - set(context.venues))
    if others:
        yield None, f"the dataset does not declare the venue {others[0]}"


_LARGEST: Final = Decimal(10) ** 29


def _values(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    for row in rows:
        missing = [name for name in (*PRICES, "volume") if row.values.get(name) is None]
        if missing:
            yield row.record, f"no value for {', '.join(missing)}"
        for name, value in row.values.items():
            if value is None:
                continue
            exponent = value.normalize().as_tuple().exponent
            if not isinstance(exponent, int) or exponent < -9 or abs(value) >= _LARGEST:
                yield row.record, f"{name} has more digits than can be stored"


def _known(row: Candidate, *names: str) -> list[Decimal]:
    return [value for name in names if (value := row.values.get(name)) is not None]


def _ohlc(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    for row in rows:
        high, low = row.values.get("high"), row.values.get("low")
        if high is not None and any(value > high for value in _known(row, "open", "low", "close")):
            yield row.record, "the high is not the highest price"
        elif low is not None and any(value < low for value in _known(row, "open", "high", "close")):
            yield row.record, "the low is not the lowest price"


def _positive(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    for row in rows:
        for name, value in row.values.items():
            if value is None:
                continue
            if name in ("volume", "turnover"):
                if value < 0:
                    yield row.record, f"{name} is negative"
            elif value <= 0:
                yield row.record, f"{name} is not positive"


def _calendar(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    known: dict[tuple[str, date], str | None] = {}
    for row in rows:
        key = (row.venue, row.day)
        if key not in known:
            known[key] = _not_a_session(
                context.calendars.get(row.venue), row.day, context.received_at
            )
        reason = known[key]
        if reason is not None:
            yield row.record, reason


def _not_a_session(
    calendar: VersionedCalendar | None, day: date, received_at: datetime | None
) -> str | None:
    if calendar is None:
        return "the venue has no calendar"
    try:
        if calendar.is_session(SessionDate(day)):
            closes = calendar.session_close(SessionDate(day))
            if received_at is not None and received_at < closes:
                return "the session had not closed when the file arrived"
            return None
    except NotFoundError:
        return f"{calendar.ref} does not cover the day"
    return f"no session in {calendar.ref}"


def _duplicates(rows: Sequence[Candidate], context: Context) -> Iterator[tuple[int | None, str]]:
    groups: dict[tuple[ListingId, date], list[Candidate]] = defaultdict(list)
    for row in rows:
        groups[(row.listing_id, row.day)].append(row)
    for group in groups.values():
        if len(group) == 1:
            continue
        first = group[0]
        if all((r.values, r.currency) == (first.values, first.currency) for r in group):
            for row in group[1:]:
                yield row.record, f"repeats record {first.record}"
        else:  # nothing says which one is right
            for row in group:
                yield row.record, "another record of the file has other values for this bar"


def _rule(number: str, scope: Scope, check: Check) -> Rule:
    return Rule(number, 1, scope, Severity.BLOCKING, check)


#: Every rule whose failure keeps a row or a file out.
BLOCKING: Final = RuleSet(
    "blocking/1",
    (
        _rule("V01", Scope.FILE, _expected),
        _rule("V01", Scope.FILE, _venue),
        _rule("V01", Scope.ROW, _values),
        _rule("V02", Scope.ROW, _ohlc),
        _rule("V03", Scope.ROW, _positive),
        _rule("V04", Scope.ROW, _calendar),
        _rule("V05", Scope.ROW, _duplicates),
    ),
)
