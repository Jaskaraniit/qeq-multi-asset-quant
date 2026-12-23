"""The one definition of "known at K" (P2-I03; P2-D04, P2-D06).

* A fact is visible at K when its ``available_at`` is not after K. A fact of class
  ``unknown`` has no ``available_at`` and is never visible.
* Of several visible revisions, the one with the latest ``available_at`` counts, and of
  those with the same ``available_at`` the highest revision. Taking the highest revision
  alone would be wrong: a later repair of an old value would replace the newer value.
* ``recorded_at`` plays no part.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from qeq.core.errors import DataValidationError
from qeq.core.time import utc_instant
from qeq.data.model.knowledge import FactTimes

__all__ = ["Revision", "known_at", "vintage_order", "visible", "within"]


@dataclass(frozen=True, slots=True)
class Revision[T]:
    """One stored revision of a record. Revisions of a reference record start at 1."""

    record: T
    revision: int
    times: FactTimes


def within(as_of: datetime, until: datetime | None) -> datetime:
    """``as_of`` in UTC. An error if it is after ``until``, the end of what a snapshot was
    made for: later knowledge may be missing there, and nobody would see it."""
    as_of = utc_instant(as_of, field_path="as_of")
    if until is not None and as_of > until:
        raise DataValidationError(
            f"the snapshot answers questions up to {until.isoformat()}",
            details={"reason": "after_ceiling", "as_of": as_of.isoformat()},
        )
    return as_of


def visible(times: FactTimes, as_of: datetime) -> bool:
    """Whether the public could know the fact at ``as_of``."""
    return times.available_at is not None and times.available_at <= as_of


def vintage_order(available_at: datetime | None, revision: int) -> tuple[bool, datetime, int]:
    """Sort key of the revisions of one record: the last one counts (P2-D06). A revision of
    unknown availability comes first, because it is never visible."""
    return available_at is not None, available_at or datetime.min.replace(tzinfo=UTC), revision


def known_at[T](revisions: Iterable[Revision[T]], as_of: datetime) -> Revision[T] | None:
    """The revision of **one** record that counts at ``as_of``, or ``None``."""
    as_of = utc_instant(as_of, field_path="as_of")
    found = [r for r in revisions if visible(r.times, as_of)]
    return max(found, key=lambda r: vintage_order(r.times.available_at, r.revision), default=None)
