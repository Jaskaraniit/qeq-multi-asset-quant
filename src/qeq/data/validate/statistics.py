"""The rules V06 to V12: what looks wrong in stored bars (P2-I11; DATA §7).

They look at one listing's history and report; no value is changed and no bar is refused.
The thresholds are conventions, not truths, so they have a name and a version, and every
report states them. Prices become floats only for the statistics and are never stored.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from functools import cached_property
from typing import Final

import numpy as np

from qeq.assets.instrument import Listing
from qeq.core.analytics import Float64Array, to_analytics_float
from qeq.core.errors import DataValidationError
from qeq.core.ids import ListingId
from qeq.data.corporate_actions.factors import (
    DIVIDEND_TYPES,
    SPLIT_TYPES,
    dividend_factor,
    split_factor,
)
from qeq.data.model.bar_table import BarTable
from qeq.data.model.corporate_actions import CorporateAction
from qeq.data.model.quality import Severity
from qeq.data.pit.bars import column, floats

__all__ = [
    "STATISTICS",
    "THRESHOLDS",
    "Evidence",
    "History",
    "PriceBand",
    "Statistic",
    "Thresholds",
]


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Every number that the statistical rules use."""

    name: str
    #: V07: sessions with the same close and no volume.
    stale_sessions: int
    #: V08, V11: earlier sessions that are looked at, and how many there must be.
    window: int
    minimum_history: int
    #: V08: times the median absolute deviation, and a smallest move below which nothing counts.
    outlier_deviations: int
    smallest_move: Decimal
    #: V09: ratios of shares after to before that are looked for, with a relative tolerance.
    ratios: tuple[tuple[int, int], ...]
    ratio_tolerance: Decimal
    #: V09: relative difference between a recorded split and the price.
    split_residual: Decimal
    #: V11: times the median volume.
    volume_multiple: int
    #: V12: relative difference between two datasets.
    source_tolerance: Decimal


THRESHOLDS: Final = Thresholds(
    name="statistics/1",
    stale_sessions=5,
    window=60,
    minimum_history=20,
    outlier_deviations=10,
    smallest_move=Decimal("0.05"),
    ratios=((3, 2), (2, 1), (3, 1), (4, 1), (5, 1), (10, 1)),
    ratio_tolerance=Decimal("0.03"),
    split_residual=Decimal("0.2"),
    volume_multiple=50,
    source_tolerance=Decimal("0.005"),
)


@dataclass(frozen=True, slots=True)
class PriceBand:
    """A documented limit on the move of one listing from the previous close."""

    listing_id: ListingId
    valid_from: date
    #: Up to, but not including; ``None`` = no end.
    valid_to: date | None
    limit: Decimal
    source: str

    def covers(self, listing_id: ListingId, day: date) -> bool:
        return (
            listing_id == self.listing_id
            and self.valid_from <= day
            and (self.valid_to is None or day < self.valid_to)
        )


def _float(value: Decimal | Fraction) -> float:
    if isinstance(value, Fraction):
        value = Decimal(value.numerator) / Decimal(value.denominator)
    return to_analytics_float(value, purpose="quality")


@dataclass(frozen=True)
class History:
    """The bars of one listing, one for each session, in order. No withdrawn ones."""

    listing: Listing
    table: BarTable
    #: The known corporate actions of its instrument.
    actions: tuple[CorporateAction, ...] = ()
    #: Sessions on which a bar is expected.
    expected: tuple[date, ...] = ()
    #: Sessions for which a file had a row that was rejected.
    rejected: frozenset[date] = frozenset()

    @cached_property
    def days(self) -> list[date]:
        found: list[date] = column(self.table, "session_date").to_pylist()
        return found

    @cached_property
    def close(self) -> Float64Array:
        return floats(self.table, "close", purpose="quality")

    @cached_property
    def volume(self) -> Float64Array:
        return floats(self.table, "volume", purpose="quality")

    def exact(self, name: str, index: int) -> Decimal:
        value: Decimal = column(self.table, name)[index].as_py()
        return value

    @cached_property
    def actions_at(self) -> dict[int, list[CorporateAction]]:
        """For a bar's index: the actions with an ex-date after the bar before it."""
        found: dict[int, list[CorporateAction]] = {}
        for action in self.actions:
            index = next((i for i, d in enumerate(self.days) if d >= action.ex_date), None)
            if index:
                found.setdefault(index, []).append(action)
        return found

    def factor(self, index: int) -> Fraction | None:
        """What the recorded actions did to the price at ``index``; ``None`` if one of
        them has an effect that QEQ cannot calculate."""
        product = Fraction(1)
        actions = self.actions_at.get(index, ())
        try:
            for action in actions:
                if action.type in SPLIT_TYPES:
                    product *= split_factor(action)
            for action in actions:
                if action.type in DIVIDEND_TYPES:
                    close, code = self.exact("close", index - 1), self.listing.spec.quote_currency
                    product *= dividend_factor(action, close, code.code)
                elif action.type not in SPLIT_TYPES:
                    return None
        except DataValidationError:
            return None
        return product

    @cached_property
    def returns(self) -> Float64Array:
        """Log return of each bar after the first, without the effect of known actions."""
        found = np.diff(np.log(self.close))
        for index in self.actions_at:
            factor = self.factor(index)
            found[index - 1] = (
                np.nan if factor is None else found[index - 1] - np.log(_float(factor))
            )
        return found


@dataclass(frozen=True, slots=True)
class Evidence:
    """What a rule needs besides the listing's own history."""

    thresholds: Thresholds = THRESHOLDS
    bands: Sequence[PriceBand] = ()
    #: Closes of a second dataset for this listing.
    other: Mapping[date, Decimal] | None = None


type Observe = Callable[[History, Evidence], Iterator[tuple[date, str]]]


@dataclass(frozen=True, slots=True)
class Statistic:
    rule_id: str
    version: int
    severity: Severity
    observe: Observe

    @property
    def name(self) -> str:
        return f"{self.rule_id}/{self.version}"


def _gaps(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V06. A gap is one observation, at its first session."""
    present = set(history.days)
    gap: list[date] = []
    for day in history.expected:
        if day not in present:
            gap.append(day)
        elif gap:
            yield gap[0], _gap_text(gap, history)
            gap = []
    if gap:
        yield gap[0], "no bar from this session on"


def _gap_text(gap: Sequence[date], history: History) -> str:
    rejected = len(history.rejected.intersection(gap))
    text = "no bar" if len(gap) == 1 else f"first of {len(gap)} sessions without a bar"
    return f"{text}; {rejected} rejected" if rejected else text


def _stale(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V07."""
    wanted, run = evidence.thresholds.stale_sessions, 0
    same = (np.diff(history.close) == 0) & (history.volume[1:] == 0)
    for index, unchanged in enumerate(same.tolist(), 1):
        run = run + 1 if unchanged else 0
        if run == wanted:
            first = history.days[index - wanted + 1]
            yield first, f"the same close without volume for {wanted} sessions or more"


def _earlier(values: Float64Array, index: int, t: Thresholds) -> Float64Array | None:
    """The finite values in the window before ``index``, or ``None`` if they are too few."""
    found: Float64Array = values[max(0, index - t.window) : index]
    found = found[np.isfinite(found)]
    return found if len(found) >= t.minimum_history else None


def _outliers(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V08: a move that is large by itself and against the recent past."""
    t, returns = evidence.thresholds, history.returns
    for index in np.flatnonzero(np.abs(returns) > _float(t.smallest_move)).tolist():
        earlier = _earlier(returns, index, t)
        if earlier is None:
            continue
        middle = np.median(earlier)
        deviation = np.median(np.abs(earlier - middle))
        if abs(returns[index] - middle) > t.outlier_deviations * deviation:
            yield history.days[index + 1], "a return far outside the recent range"


def _unexplained(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V09, in both directions: a jump without an action, an action without its jump."""
    t = evidence.thresholds
    tolerance, residual = _float(t.ratio_tolerance), _float(t.split_residual)
    jumps = history.close[1:] / history.close[:-1]
    shapes = [
        (f"{after}:{before}", _float(Fraction(before, after)))
        for one, two in t.ratios
        for after, before in ((one, two), (two, one))
    ]
    for index, jump in enumerate(jumps.tolist(), 1):
        actions = history.actions_at.get(index, [])
        splits = [a for a in actions if a.type in SPLIT_TYPES]
        factor = history.factor(index)
        if factor is None:
            continue
        if splits:
            if abs(jump / _float(factor) - 1) > residual:
                ratio = f"{splits[0].ratio_numerator}:{splits[0].ratio_denominator}"
                yield (
                    history.days[index],
                    f"the price does not show the recorded {splits[0].type.value} {ratio}",
                )
            continue
        for name, shape in shapes:
            if abs(jump / shape - 1) <= tolerance:
                yield (
                    history.days[index],
                    f"the price moved like a change of shares {name}, and none is recorded",
                )


def _bands(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V10, with exact numbers."""
    for index, day in enumerate(history.days):
        band = next((b for b in evidence.bands if b.covers(history.listing.listing_id, day)), None)
        factor = history.factor(index)
        if not index or band is None or factor is None:
            continue
        base = Fraction(history.exact("close", index - 1)) * factor
        limit = Fraction(band.limit)
        high, low = (Fraction(history.exact(name, index)) for name in ("high", "low"))
        if high > base * (1 + limit) or low < base * (1 - limit):
            yield day, f"outside the price band of {band.limit}"


def _volumes(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V11, in shares of the first day, so that a split is no anomaly."""
    t, shares = evidence.thresholds, history.volume.copy()
    for index, actions in history.actions_at.items():
        if history.factor(index) is not None:
            for action in actions:
                if action.type in SPLIT_TYPES:
                    shares[index:] *= _float(split_factor(action))
    for index in range(t.minimum_history, len(shares)):
        earlier = _earlier(shares, index, t)
        median = 0 if earlier is None else np.median(earlier)
        if median > 0 and shares[index] > t.volume_multiple * median:
            yield history.days[index], f"volume above {t.volume_multiple} times the recent median"


def _sources(history: History, evidence: Evidence) -> Iterator[tuple[date, str]]:
    """V12, with exact numbers."""
    tolerance = Fraction(evidence.thresholds.source_tolerance)
    closes = column(history.table, "close").to_pylist()
    for day, close in zip(history.days, closes, strict=True):
        other = (evidence.other or {}).get(day)
        if other is not None and abs(Fraction(close) - Fraction(other)) > tolerance * abs(
            Fraction(other)
        ):
            yield day, "the close differs from the second dataset"


_W, _I = Severity.WARNING, Severity.INFO
STATISTICS: Final = (
    Statistic("V06", 1, _W, _gaps),
    Statistic("V07", 1, _W, _stale),
    Statistic("V08", 1, _W, _outliers),
    Statistic("V09", 1, _W, _unexplained),
    Statistic("V10", 1, _W, _bands),
    Statistic("V11", 1, _I, _volumes),
    Statistic("V12", 1, _W, _sources),
)
