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
from datetime import datetime

from qeq.core.time import utc_instant
from qeq.data.model.knowledge import FactTimes

__all__ = ["Revision", "known_at", "visible"]


@dataclass(frozen=True, slots=True)
class Revision[T]:
    """One stored revision of a record. Revisions of a reference record start at 1."""

    record: T
    revision: int
    times: FactTimes


def visible(times: FactTimes, as_of: datetime) -> bool:
    """Whether the public could know the fact at ``as_of``."""
    return times.available_at is not None and times.available_at <= as_of


def known_at[T](revisions: Iterable[Revision[T]], as_of: datetime) -> Revision[T] | None:
    """The revision of **one** record that counts at ``as_of``, or ``None``."""
    as_of = utc_instant(as_of, field_path="as_of")
    found = [r for r in revisions if visible(r.times, as_of)]
    return max(found, key=lambda r: (r.times.available_at, r.revision), default=None)
