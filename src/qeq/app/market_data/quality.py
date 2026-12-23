"""What looks wrong in a stored dataset (P2-I11; DATA §7, P2-D16).

Runs V06 to V12 over the bars that count now. Issues are stored; the bars stay as they are.
A rule that could not run is named with the reason, so silence never passes for a clean
result.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Container, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from qeq.app.market_data.ingest import newest_calendars
from qeq.assets.instrument import Listing
from qeq.core.errors import DataValidationError
from qeq.core.ids import ListingId
from qeq.core.ports import Clock
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.model.bar_table import BarTable, RowStatus
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.quality import Finding, QualityIssue
from qeq.data.pit.bars import by_listing, column, latest_vintage
from qeq.data.ports import CuratedStore
from qeq.data.validate.statistics import (
    STATISTICS,
    THRESHOLDS,
    Evidence,
    History,
    PriceBand,
    Statistic,
    Thresholds,
)

__all__ = ["Coverage", "QualityCheck", "QualityReport"]


@dataclass(frozen=True, slots=True)
class Coverage:
    """Bars of one listing against the calendar."""

    listing_id: ListingId
    symbol: str
    venue: str
    expected: int
    bars: int


@dataclass(frozen=True, slots=True)
class QualityReport:
    dataset_id: str
    thresholds: Thresholds
    #: The bars that counted at this moment were looked at.
    as_of: datetime
    first: date
    last: date
    coverage: tuple[Coverage, ...]
    #: Observations of each rule that ran, zeros included.
    counts: Mapping[str, int]
    #: ``rule: why it did not run``.
    not_run: Mapping[str, str]
    #: Venues whose calendar covers only a part of the range: V06 saw only that part.
    limits: tuple[str, ...]
    issues: tuple[QualityIssue, ...]

    @property
    def missing(self) -> int:
        return sum(c.expected - c.bars for c in self.coverage)


@dataclass(frozen=True)
class QualityCheck:
    unit_of_work: Callable[[], AbstractContextManager[Any]]
    curated: CuratedStore
    clock: Clock
    rules: tuple[Statistic, ...] = STATISTICS
    thresholds: Thresholds = field(default=THRESHOLDS)

    def run(
        self,
        dataset_id: str,
        *,
        first: date | None = None,
        last: date | None = None,
        other_dataset: str | None = None,
        bands: Sequence[PriceBand] = (),
    ) -> QualityReport:
        """Check the sessions from ``first`` to ``last``; without them, all that are stored."""
        as_of = self.clock.now()
        with self.unit_of_work() as unit:
            dataset = unit.datasets.declaration(dataset_id)
            if dataset.kind is not DatasetKind.BAR_DAILY:
                raise DataValidationError(
                    f"{dataset_id} does not hold daily bars", details={"reason": "kind"}
                )
            bars = self._bars(unit, dataset_id, as_of)
            if not len(bars) and (first is None or last is None):
                raise DataValidationError(
                    f"{dataset_id} has no bars", details={"reason": "no_bars"}
                )
            days = column(bars, "session_date").to_pylist()
            first, last = first or min(days), last or max(days)
            tables = by_listing(bars.between(first, last))
            others = (
                {}
                if other_dataset is None
                else by_listing(self._bars(unit, other_dataset, as_of).between(first, last))
            )
            calendars = newest_calendars(unit, dataset)
            batches = {b.batch_id for b in unit.batches.of_dataset(dataset_id)}
            histories = [
                self._history(unit, listing, tables, calendars, (first, last), as_of, batches)
                for listing in _listings(unit, dataset.provider, tables)
            ]
            not_run = _reasons(other_dataset, bands, histories, calendars)
            issues: list[QualityIssue] = []
            counts: Counter[str] = Counter()
            for rule in self.rules:
                if rule.rule_id in not_run:
                    continue
                counts[rule.name] = 0
                for history in histories:
                    listing = history.listing
                    evidence = Evidence(
                        self.thresholds, bands, _closes(others.get(str(listing.listing_id)))
                    )
                    for day, reason in rule.observe(history, evidence):
                        counts[rule.name] += 1
                        issues.append(
                            QualityIssue(
                                dataset_id,
                                Finding(rule.name, reason),
                                rule.severity,
                                listing.exchange.mic,
                                listing.listing_id,
                                day,
                            )
                        )
            unit.quality.add_issues(issues)
        coverage = tuple(
            Coverage(
                h.listing.listing_id,
                h.listing.symbol,
                h.listing.exchange.mic,
                len(h.expected),
                len(h.days),
            )
            for h in histories
        )
        return QualityReport(
            dataset_id,
            self.thresholds,
            as_of,
            first,
            last,
            coverage,
            dict(counts),
            not_run,
            tuple(
                f"{c.ref} covers {c.version.first_day} to {c.version.last_day}"
                for _, c in sorted(calendars.items())
                if first < c.version.first_day or c.version.last_day < last
            ),
            tuple(issues),
        )

    def _bars(self, unit: Any, dataset_id: str, as_of: datetime) -> BarTable:
        """The rows that count at ``as_of``, without withdrawn ones."""
        table = latest_vintage(self.curated.read(unit.curated.of_dataset(dataset_id)), as_of)
        status = column(table, "status").to_numpy(zero_copy_only=False)
        return BarTable(table.arrow.filter(status == RowStatus.ACTIVE))

    def _history(
        self,
        unit: Any,
        listing: Listing,
        tables: Mapping[str, BarTable],
        calendars: Mapping[str, VersionedCalendar],
        checked: tuple[date, date],
        as_of: datetime,
        batches: Container[str],
    ) -> History:
        calendar = calendars.get(listing.exchange.mic)
        return History(
            listing,
            tables.get(str(listing.listing_id), BarTable.from_rows(())),
            unit.actions.for_instrument(listing.instrument_id, as_of),
            () if calendar is None else _expected(listing, calendar, checked),
            unit.quality.rejected_days(listing.listing_id, batches),
        )


def _listings(unit: Any, provider: str, tables: Mapping[str, BarTable]) -> list[Listing]:
    """Every listing that the provider has a code for, and every one with a bar."""
    wanted = {ListingId.from_str(text) for text in tables}
    wanted |= {symbol.listing_id for symbol in unit.symbols.of_provider(provider)}
    return [unit.listings.get(listing_id) for listing_id in sorted(wanted)]


def _expected(
    listing: Listing, calendar: VersionedCalendar, checked: tuple[date, date]
) -> tuple[date, ...]:
    """The sessions of the listing's life inside the checked range and the calendar."""
    start = max(checked[0], listing.valid_from, calendar.version.first_day)
    end = min(checked[1], calendar.version.last_day)
    if end < start:
        return ()
    return tuple(
        s.value
        for s in calendar.sessions(SessionDate(start), SessionDate(end))
        if listing.is_valid_on(s.value)
    )


def _reasons(
    other: str | None,
    bands: Sequence[PriceBand],
    histories: Sequence[History],
    calendars: Mapping[str, VersionedCalendar],
) -> dict[str, str]:
    found = {}
    without = {h.listing.exchange.mic for h in histories} - set(calendars)
    if without:
        found["V06"] = f"no calendar for {', '.join(sorted(without))}"
    if not bands:
        found["V10"] = "no price band is known"
    if other is None:
        found["V12"] = "no second dataset was given"
    return found


def _closes(table: BarTable | None) -> dict[date, Decimal]:
    if table is None:
        return {}
    days, closes = (column(table, name).to_pylist() for name in ("session_date", "close"))
    return dict(zip(days, closes, strict=True))
