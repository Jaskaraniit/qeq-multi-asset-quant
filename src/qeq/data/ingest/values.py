"""Fixings and interest rates from a file (P2-I15; P2-D21).

Layout ``qeq-values/1``: ``series``, ``day``, ``value`` as published, ``published_on`` if it is
not the usual day, and ``withdrawn``. When a value became public:

* at the series' documented clock time on its documented day, or on ``published_on``;
* without a documented time, when the day of the fixing (or ``published_on``) ends;
* a changed or withdrawn value counts from its receipt;
* in every case not later than the receipt.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any, Final, Protocol
from zoneinfo import ZoneInfo

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import NotFoundError
from qeq.core.ports import Clock
from qeq.core.time import utc_instant
from qeq.data.curated import CuratedFiles
from qeq.data.fx.series import SeriesCatalog
from qeq.data.ingest.records import Counts, FactArrival, FileRecord, Layout, RefusedError
from qeq.data.model.bar_table import Cause, RowStatus
from qeq.data.model.curated import Partition
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.knowledge import end_of_day
from qeq.data.model.rates import NO_VENUE, SeriesDefinition, SeriesKind, StoredValue, ValueTable
from qeq.data.pit.selection import vintage_order
from qeq.data.ports import ValueStore

__all__ = ["VALUES_LAYOUT", "ValueFileReader", "ValueRow"]

VALUES_LAYOUT: Final = Layout(
    "qeq-values/1", ("series", "day", "value", "published_on", "withdrawn")
)
_KINDS: Final = {
    DatasetKind.FX_FIXING: SeriesKind.FX_FIXING,
    DatasetKind.RATE_SERIES: SeriesKind.INTEREST_RATE,
}


@dataclass(frozen=True, slots=True)
class ValueRow:
    """A record as revision 0, and the revisions of the same day that are stored."""

    row: StoredValue
    stored: tuple[StoredValue, ...]


class ValueUnit(Protocol):
    @property
    def series(self) -> SeriesCatalog: ...
    @property
    def curated(self) -> CuratedFiles: ...


def _at(day: date, clock: str, zone: str) -> datetime:
    return utc_instant(datetime.combine(day, time.fromisoformat(clock), ZoneInfo(zone)))


def _public(series: SeriesDefinition, day: date, published_on: date | None) -> tuple[datetime, str]:
    """When the value of ``day`` was public, and the rule that says so."""
    if series.published_at is not None:
        on = published_on or day + timedelta(days=series.published_days_after)
        return _at(on, series.published_at, series.zone), "series-publication/1"
    return end_of_day(published_on or day, series.zone), "published-day-end/1"


@dataclass(frozen=True)
class ValueFileReader:
    """Reads ``qeq-values/1`` into the curated store. One reader for each kind of dataset."""

    kind: DatasetKind
    values: ValueStore
    clock: Clock
    layout: Layout = VALUES_LAYOUT

    def examine(
        self, records: Sequence[FileRecord], unit: ValueUnit, arrival: FactArrival
    ) -> tuple[dict[int, ValueRow], dict[int, RefusedError]]:
        """The observation of each record, or why it has none. Stores nothing."""
        history: dict[tuple[str, date], list[StoredValue]] = defaultdict(list)
        for row in self.values.read(unit.curated.of_dataset(arrival.dataset_id)).rows():
            history[(row.series_id, row.day)].append(row)
        found: dict[int, ValueRow] = {}
        refused: dict[int, RefusedError] = {}
        times = Counter((r.find_text("series"), r.find_text("day")) for r in records)
        for record in records:
            try:
                if times[(record.text("series"), record.text("day"))] > 1:
                    raise RefusedError("the file has this day more than once", "V05/1")
                made = self._one(record, unit, arrival)
                stored = tuple(history[(made.series_id, made.day)])
                if made.status is RowStatus.WITHDRAWN and not stored:
                    raise RefusedError("nothing is stored that could be withdrawn")
                found[record.record] = ValueRow(made, stored)
            except RefusedError as error:
                refused[record.record] = error
        return found, refused

    def _one(self, record: FileRecord, unit: ValueUnit, arrival: FactArrival) -> StoredValue:
        try:
            series = unit.series.get(record.text("series"))
        except NotFoundError as error:
            raise RefusedError(error.message, "N01/1") from None
        if series.dataset_id != arrival.dataset_id or series.kind is not _KINDS[self.kind]:
            raise RefusedError(f"{series.series_id} belongs to another dataset", "N01/1")
        day, withdrawn = record.day("day"), record.flag("withdrawn")
        value = record.find_number("value")
        if (value is None) != withdrawn:
            raise RefusedError("a value, or withdrawn, and not both")
        if value is not None:
            exponent = value.as_tuple().exponent
            if not isinstance(exponent, int) or exponent < -12 or abs(value) >= 10**25:
                raise RefusedError("the value has more digits than can be stored")
            if series.kind is SeriesKind.FX_FIXING and value <= 0:
                raise RefusedError("an exchange rate is greater than zero", "V03/1")
        event = _at(day, series.fixed_at, series.zone)
        if event > arrival.received_at:
            raise RefusedError("fixed after the receipt of the file", "V04/1")
        public, rule = _public(series, day, record.find_day("published_on"))
        if public < event:
            raise RefusedError("published before it was fixed")
        observed = arrival.received_at < public
        return StoredValue(
            series.series_id,
            day,
            0,
            RowStatus.WITHDRAWN if withdrawn else RowStatus.ACTIVE,
            Cause.WITHDRAWAL if withdrawn else Cause.FIRST,
            value,
            event,
            arrival.received_at if observed else public,
            AvailabilityClass.OBSERVED if observed else AvailabilityClass.MODELLED,
            None if observed else rule,
            0,
            arrival.batch_id,
            arrival.received_at,
        )

    def store(
        self, found: Sequence[tuple[FileRecord, ValueRow]], unit: ValueUnit, arrival: FactArrival
    ) -> Counts:
        """Store new values and changes, in one file for each year."""
        counts, years = Counts(), defaultdict[int, list[StoredValue]](list)
        now = self.clock.now()
        for _, item in found:
            row = self._revision(item, arrival, counts)
            if row is not None:
                years[row.day.year].append(replace(row, recorded_at=now))
        files: list[Any] = [
            self.values.write(
                Partition(arrival.dataset_id, NO_VENUE, year),
                arrival.batch_id,
                ValueTable.from_rows(rows),
            )
            for year, rows in sorted(years.items())
        ]
        unit.curated.register(files, self.values)
        return counts

    def _revision(self, item: ValueRow, arrival: FactArrival, counts: Counts) -> StoredValue | None:
        """The row to store, or ``None`` if the record says nothing new."""
        if not item.stored:
            counts.first += 1
            return item.row
        newest = max(item.stored, key=lambda r: vintage_order(r.available_at, r.revision))
        if (newest.status, newest.value) == (item.row.status, item.row.value):
            counts.unchanged += 1
            return None
        withdrawn = item.row.status is RowStatus.WITHDRAWN
        if withdrawn:
            counts.withdrawn += 1
        else:
            counts.changed += 1
        return replace(
            item.row,
            revision=max(r.revision for r in item.stored) + 1,
            cause=Cause.WITHDRAWAL if withdrawn else Cause.PROVIDER_CORRECTION,
            available_at=arrival.received_at,
            availability_class=AvailabilityClass.MODELLED,
            availability_rule="receipt/1",
        )
