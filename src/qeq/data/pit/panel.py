"""What a point-in-time read returns (P2-I12; P2-D19).

Every cell of a panel is a bar or exactly one reason why there is none. Values are only
given out together with the reasons, so nobody can mistake a gap for a number.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum
from functools import cached_property
from typing import Final

import numpy as np
import numpy.typing as npt

from qeq.core.analytics import Float64Array, decimal_column_to_float64
from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DomainValidationError, NotFoundError
from qeq.core.ids import ListingId
from qeq.data.model.bar_table import AVAILABILITY_CODES

__all__ = ["SCALE", "BarPanel", "Cell", "SessionRange"]

#: Decimal places of the stored numbers.
SCALE: Final = 9


class Cell(IntEnum):
    """A bar, or why there is none. Computed only from what was known at K."""

    PRESENT = 0
    #: The venue had no session on that day.
    NOT_A_SESSION = 1
    #: The listing did not exist on that day, as far as was known.
    NOT_LISTED = 2
    #: The dataset publishes the values of that session after K.
    NOT_YET_AVAILABLE = 3
    #: The values should have been public by then, and there are none.
    NO_OBSERVATION = 4
    #: As before, and a file had a row that was refused.
    REJECTED = 5
    #: The provider stopped serving the bar.
    WITHDRAWN = 6
    #: Nobody can say when the values of that session became public.
    UNKNOWN_AVAILABILITY = 7


@dataclass(frozen=True, slots=True)
class SessionRange:
    """Session dates from ``first`` to ``last``, both included."""

    first: date
    last: date

    def __post_init__(self) -> None:
        if type(self.first) is not date or type(self.last) is not date or self.last < self.first:
            raise DomainValidationError(
                "sessions", "a first and a last day, in order", details={"reason": "invalid_range"}
            )


type Status = npt.NDArray[np.int8]


@dataclass(frozen=True, eq=False)
class BarPanel:
    """**Unadjusted** daily bars of some listings on some days, as known at ``as_of``."""

    dataset_id: str
    #: The snapshot it was read from, if any.
    snapshot_id: str | None
    as_of: datetime
    listings: tuple[ListingId, ...]
    days: tuple[date, ...]
    #: Trading currency of each listing; ``None`` if it has no bar.
    currencies: tuple[str | None, ...]
    #: :class:`Cell` for each listing (row) and day (column).
    status: Status
    #: Code of the availability class of each bar, -1 where there is none.
    availability: Status
    #: Exact values as 128-bit integers of nine decimals: listing, day, low and high word.
    words: Mapping[str, npt.NDArray[np.int64]]
    #: Where a field has a value. A bar can lack ``turnover`` and ``vwap``.
    present: Mapping[str, npt.NDArray[np.bool_]]

    def __post_init__(self) -> None:
        arrays = (*self.words.values(), *self.present.values())
        for array in (self.status, self.availability, *arrays):
            array.setflags(write=False)

    def has(self, field: str) -> npt.NDArray[np.bool_]:
        """Where ``field`` has a value."""
        if field not in self.present:
            raise NotFoundError(
                f"the panel was read without {field}", details={"field": field, "reason": "field"}
            )
        return self.present[field]

    def cells(self, field: str) -> tuple[Float64Array, Status]:
        """Values as ``float64``, NaN where there is none, and the status of every cell."""
        valid = self.has(field)
        values = decimal_column_to_float64(
            self.words[field].reshape(-1, 2), SCALE, purpose="panel", valid=valid.reshape(-1)
        ).reshape(self.status.shape)
        values.setflags(write=False)
        return values, self.status

    def exact(self, field: str, listing: int, day: int) -> Decimal:
        """The stored number of one bar, by its position in the panel."""
        if not self.has(field)[listing, day]:
            why = Cell(int(self.status[listing, day])).name
            raise NotFoundError(f"no {field}: {why}", details={"reason": why.lower()})
        return Decimal(unscaled(self.words[field], listing, day)).scaleb(-SCALE)

    @cached_property
    def profile(self) -> Mapping[AvailabilityClass, int]:
        """How many bars of each availability class the panel holds."""
        return {
            member: int(np.count_nonzero(self.availability == code))
            for member, code in AVAILABILITY_CODES.items()
        }


def unscaled(words: npt.NDArray[np.int64], listing: int, day: int) -> int:
    low, high = (int(word) for word in words[listing, day])
    return (high << 64) | (low & (2**64 - 1))
