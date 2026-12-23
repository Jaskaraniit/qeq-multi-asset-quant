"""How complete a universe is, for one venue and year (P2-I14; P2-D18).

``complete`` is never assumed. It follows from an uninterrupted archive of whole-market
files, or from a record that names its evidence. Any sign to the contrary wins.
"""

from __future__ import annotations

from datetime import date

from qeq.core.errors import NotFoundError
from qeq.core.time import SessionDate
from qeq.data.model.dataset import Delisted
from qeq.data.model.universe import Completeness, UniverseDefinition, UniverseKind
from qeq.data.repositories import Repositories

__all__ = ["completeness", "of_bars"]

type Verdict = tuple[Completeness, str]


def completeness(
    facts: Repositories, universe: UniverseDefinition, venue: str, year: int
) -> Verdict:
    """The value and the reason for it."""
    if universe.kind is not UniverseKind.IMPORTED:
        return of_bars(facts, universe.dataset_id, venue, year)
    if universe.whole_market:
        missing = _missing(facts, universe.universe_id, venue, year)
        if missing:
            return (
                Completeness.INCOMPLETE,
                f"{len(missing)} listings of {venue} in {year} are no members: "
                + ", ".join(missing[:5]),
            )
    recorded = facts.universes.recorded_completeness(universe.universe_id, venue, year)
    if recorded is None:
        return Completeness.UNKNOWN, "nobody has recorded evidence"
    return recorded.value, recorded.evidence or "recorded without evidence"


def _missing(facts: Repositories, universe_id: str, venue: str, year: int) -> list[str]:
    """Symbols of stored listings that lived in ``year`` and were never a member then."""
    first, end = date(year, 1, 1), date(year + 1, 1, 1)

    def lived(start: date, stop: date | None) -> bool:
        return start < end and (stop is None or stop > first)

    members = {
        m.listing_id for m in facts.universes.latest(universe_id) if lived(m.valid_from, m.valid_to)
    }
    return sorted(
        listing.symbol
        for listing in facts.listings.of_venue(venue)
        if lived(listing.valid_from, listing.valid_to) and listing.listing_id not in members
    )


def of_bars(facts: Repositories, dataset_id: str, venue: str, year: int) -> Verdict:
    """Of a rule over bars: whether the archive holds a whole-market file for each session."""
    dataset = facts.datasets.declaration(dataset_id)
    if facts.datasets.provider(dataset.provider).delisted is Delisted.EXCLUDED:
        return Completeness.INCOMPLETE, "the provider leaves out companies that were delisted"
    commits = [
        c for c in facts.batches.commits(dataset_id) if any(s.venue == venue for s in c.complete)
    ]
    if not commits:
        return Completeness.UNKNOWN, "no file is declared complete for this venue"
    try:
        calendar = facts.calendars.get(venue.lower())
    except NotFoundError:
        return Completeness.UNKNOWN, "the venue has no calendar"
    first = max(date(year, 1, 1), calendar.version.first_day)
    last = min(date(year, 12, 31), calendar.version.last_day)
    if first != date(year, 1, 1) or last != date(year, 12, 31):
        return Completeness.UNKNOWN, f"{calendar.ref} does not cover all of {year}"
    received = max(c.received_at for c in commits)
    sessions = [
        s
        for s in calendar.sessions(SessionDate(first), SessionDate(last))
        if calendar.session_close(s) < received
    ]
    covered = [
        s for s in sessions if any(p.covers(venue, s.value) for c in commits for p in c.complete)
    ]
    if not covered:
        return Completeness.UNKNOWN, f"no file is declared complete in {year}"
    if len(covered) < len(sessions):
        return (
            Completeness.INCOMPLETE,
            f"{len(sessions) - len(covered)} of {len(sessions)} sessions have no complete file",
        )
    unknown = sum(
        r.listing_id is None and r.session_date is not None and r.session_date.year == year
        for c in commits
        for r in facts.quality.rejections(c.batch_id)
    )
    if unknown:
        return Completeness.INCOMPLETE, f"{unknown} records of complete files have no listing"
    return Completeness.COMPLETE, f"complete files for all {len(sessions)} sessions"
