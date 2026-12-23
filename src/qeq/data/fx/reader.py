"""Fixings and rates as known at K, and explicit conversion (P2-I15; P2-D21).

Nothing converts by itself. :func:`convert` needs a fixing, and its result names the fixing
that was used. A fixing that is older than the caller allows is an error: a holiday is
bridged only by saying how far.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Context, Decimal

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataValidationError, NotFoundError
from qeq.core.money import MAX_DIGITS, FxRate, Money, Rounding, builtin_currency
from qeq.data.model.bar_table import RowStatus
from qeq.data.model.curated import CuratedFile
from qeq.data.model.knowledge import FactTimes
from qeq.data.model.rates import SeriesDefinition, SeriesKind, SeriesUnit, StoredValue, ValueTable
from qeq.data.pit.selection import Revision, known_at, within
from qeq.data.ports import ValueStore
from qeq.data.repositories import Repositories

__all__ = [
    "Converted",
    "Fixing",
    "FxReader",
    "RateObservation",
    "RateSeriesReader",
    "convert",
    "cross",
]


@dataclass(frozen=True, slots=True)
class Fixing:
    """A rate that somebody published, or one that was derived from such rates."""

    rate: FxRate
    day: date
    available_at: datetime
    availability_class: AvailabilityClass
    dataset_id: str
    series_id: str
    #: For a derived rate, the published ones that it comes from.
    inputs: tuple[Fixing, ...] = ()

    @property
    def derived(self) -> bool:
        return bool(self.inputs)

    def inverted(self, *, rounding: Rounding) -> Fixing:
        """The other direction, marked as derived."""
        return replace(self, rate=self.rate.invert(rounding=rounding), inputs=(self,))


@dataclass(frozen=True, slots=True)
class Converted:
    """Money in another currency, with the fixing that was used."""

    money: Money
    original: Money
    fixing: Fixing


def convert(
    money: Money, fixing: Fixing, *, rounding: Rounding, places: int | None = None
) -> Converted:
    """``money`` at a **named** fixing, rounded once. The fixing's base currency must be the
    currency of ``money``; the other direction needs :meth:`Fixing.inverted`."""
    return Converted(fixing.rate.convert(money, rounding=rounding, places=places), money, fixing)


def cross(first: Fixing, second: Fixing, *, rounding: Rounding) -> Fixing:
    """``first`` (A to B) and then ``second`` (B to C) as one rate from A to C, marked as
    derived. The product is rounded once, to 34 significant digits, if it is longer."""
    one, two = first.rate, second.rate
    if one.quote != two.base or one.base == two.quote:
        raise DataValidationError(
            f"{one.base}/{one.quote} and {two.base}/{two.quote} do not form a cross rate",
            details={"reason": "no_cross"},
        )
    value = Context(prec=MAX_DIGITS, rounding=str(rounding)).multiply(one.rate, two.rate)
    later = max(first, second, key=lambda f: f.available_at)
    return Fixing(
        FxRate(one.base, two.quote, value, "derived", min(one.as_of, two.as_of)),
        min(first.day, second.day),
        later.available_at,
        AvailabilityClass.MODELLED
        if AvailabilityClass.MODELLED in (first.availability_class, second.availability_class)
        else later.availability_class,
        first.dataset_id,
        f"{first.series_id}+{second.series_id}",
        (first, second),
    )


@dataclass(frozen=True, slots=True)
class RateObservation:
    """A published interest rate. ``value`` is the number as published, in ``unit``."""

    series: SeriesDefinition
    day: date
    value: Decimal
    unit: SeriesUnit
    available_at: datetime
    availability_class: AvailabilityClass

    @property
    def fraction(self) -> Decimal:
        """The annual rate as a fraction: 0.0712 for 7.12 per cent. Exact: no decimal context
        is used, so no digit can be lost."""
        if self.unit is not SeriesUnit.PERCENT:
            return self.value
        sign, digits, exponent = self.value.as_tuple()
        return Decimal((sign, digits, int(exponent) - 2))


def _plain(value: Decimal) -> Decimal:
    """The same number without the zeros that the store's twelve decimals add. No decimal
    context is used, so nothing can be rounded."""
    sign, digits, exponent = value.as_tuple()
    places = int(exponent)
    kept = list(digits)
    while places < 0 and len(kept) > 1 and kept[-1] == 0:
        kept.pop()
        places += 1
    if kept == [0]:
        return Decimal(0)
    return Decimal((sign, tuple(kept), places))


class _Values:
    """The observations of one dataset."""

    def __init__(
        self,
        facts: Repositories,
        store: ValueStore,
        dataset_id: str,
        files: Sequence[CuratedFile] | None = None,
        until: datetime | None = None,
    ) -> None:
        """``files`` are those that count; by default all that are registered. ``until`` is
        the latest knowledge time that may be asked about."""
        self._until = until
        self._facts = facts
        self._store = store
        self._files = facts.curated.of_dataset(dataset_id) if files is None else tuple(files)
        self._table: ValueTable | None = None
        self.dataset_id = dataset_id

    def _observations(self, series_id: str) -> dict[date, list[Revision[StoredValue]]]:
        if self._table is None:
            self._table = self._store.read(self._files)
        found: dict[date, list[Revision[StoredValue]]] = {}
        chosen = self._table.of_series(series_id)
        for row in chosen.rows():
            times = FactTimes(
                row.event_time,
                row.available_at,
                row.availability_class,
                row.availability_rule,
                row.recorded_at,
            )
            found.setdefault(row.day, []).append(Revision(row, row.revision, times))
        return found

    def _latest(self, series: SeriesDefinition, as_of: datetime, max_age: timedelta) -> StoredValue:
        """The newest day with a value that was public at ``as_of``."""
        as_of = within(as_of, self._until)
        if max_age < timedelta(0):
            raise DataValidationError("max_age is not negative", details={"reason": "max_age"})
        for _, revisions in sorted(self._observations(series.series_id).items(), reverse=True):
            known = known_at(revisions, as_of)
            if known is None or known.record.status is RowStatus.WITHDRAWN:
                continue
            row = known.record
            if as_of - row.event_time > max_age:
                raise DataValidationError(
                    f"the newest value of {series.series_id} is of {row.day.isoformat()}, "
                    f"older than {max_age}",
                    details={"reason": "stale", "day": row.day.isoformat()},
                )
            return row
        raise NotFoundError(
            f"no value of {series.series_id} was public then",
            details={"reason": "no_value", "series_id": series.series_id},
        )


class FxReader(_Values):
    """Implements :class:`~qeq.data.ports.FixingSource`."""

    def fixing(self, base: str, quote: str, *, as_of: datetime, max_age: timedelta) -> Fixing:
        """The newest published rate of ``base`` in ``quote``. A pair that is published only
        the other way round is not found: turning it is the caller's explicit step."""
        found = [
            s
            for s in self._facts.series.of_dataset(self.dataset_id)
            if s.kind is SeriesKind.FX_FIXING and (s.base, s.quote) == (base, quote)
        ]
        if len(found) != 1:
            raise NotFoundError(
                f"{self.dataset_id} has {len(found)} series for {base}/{quote}",
                details={"reason": "no_series" if not found else "ambiguous"},
            )
        (series,) = found
        row = self._latest(series, as_of, max_age)
        assert row.value is not None and row.available_at is not None  # noqa: S101, PT018
        return Fixing(
            FxRate(
                builtin_currency(base),
                builtin_currency(quote),
                _plain(row.value),
                series.source,
                row.event_time,
            ),
            row.day,
            row.available_at,
            row.availability_class,
            self.dataset_id,
            series.series_id,
        )


class RateSeriesReader(_Values):
    """Implements :class:`~qeq.data.ports.RateSource`."""

    def rate(self, series_id: str, *, as_of: datetime, max_age: timedelta) -> RateObservation:
        """The newest published value of an interest-rate series."""
        series = self._facts.series.get(series_id)
        if series.kind is not SeriesKind.INTEREST_RATE or series.dataset_id != self.dataset_id:
            raise NotFoundError(
                f"{series_id} is no interest rate of {self.dataset_id}",
                details={"reason": "no_series"},
            )
        row = self._latest(series, as_of, max_age)
        assert row.value is not None and row.available_at is not None  # noqa: S101, PT018
        return RateObservation(
            series,
            row.day,
            _plain(row.value),
            series.unit,
            row.available_at,
            row.availability_class,
        )
