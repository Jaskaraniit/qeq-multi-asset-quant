"""Storage of calendars, closing-price rules and trading groups (P2-I04; P2-D13, P2-D07).

A calendar version stores only the days it changes. Reading version N takes, for each day,
the entries of the highest version up to N that has any. So nothing is copied and every
old version stays readable.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from typing import Final

from qeq.core.errors import ConflictError, NotFoundError
from qeq.data.calendars.calendar import ClosingPriceRules, VersionedCalendar
from qeq.data.calendars.seeds import CompiledCalendar
from qeq.data.facts import FactKind, FactStore, by_key, latest, put_range
from qeq.data.model.knowledge import FactTimes, Recorder
from qeq.data.model.sessions import (
    CALENDAR_SCHEMA,
    CLOSING_RULE_SCHEMA,
    GROUP_SCHEMA,
    SESSION_SCHEMA,
    CalendarVersion,
    ClosingRule,
    GroupMembership,
    Session,
)
from qeq.data.pit.selection import Revision, known_at

__all__ = ["CALENDAR_KINDS", "Calendars"]

CALENDAR: Final = FactKind[CalendarVersion](
    table="trading_calendar",
    schema=CALENDAR_SCHEMA,
    version=1,
    record_type=CalendarVersion,
    columns=lambda r: {
        "calendar_id": r.calendar_id,
        "calendar_version": r.version,
        "mic": r.mic,
        "first_day": r.first_day,
        "last_day": r.last_day,
    },
    key=("calendar_id", "calendar_version"),
)
SESSION: Final = FactKind[Session](
    table="session",
    schema=SESSION_SCHEMA,
    version=1,
    record_type=Session,
    columns=lambda r: {
        "calendar_id": r.calendar_id,
        "session_date": r.day.value,
        "calendar_version": r.calendar_version,
        "kind": r.kind.value,
        "opens_at": r.opens if r.is_open else None,
        "closes_at": r.closes if r.is_open else None,
    },
    key=("calendar_id", "session_date"),
)
CLOSING_RULE: Final = FactKind[ClosingRule](
    table="closing_price_rule",
    schema=CLOSING_RULE_SCHEMA,
    version=1,
    record_type=ClosingRule,
    columns=lambda r: {
        "mic": r.mic,
        "scope": r.scope.value,
        "trading_group": r.group,
        "method": r.method.value,
        "valid_from": r.valid_from,
        "valid_to": r.valid_to,
    },
    key=("mic", "scope", "trading_group", "valid_from"),
    exclusive=("mic", "scope", "trading_group"),
    without_end=lambda r: replace(r, valid_to=None),
)
GROUP_MEMBER: Final = FactKind[GroupMembership](
    table="trading_group_member",
    schema=GROUP_SCHEMA,
    version=1,
    record_type=GroupMembership,
    columns=lambda r: {
        "listing_id": r.listing_id.value,
        "trading_group": r.group,
        "member": r.member,
        "valid_from": r.valid_from,
        "valid_to": r.valid_to,
    },
    key=("listing_id", "trading_group", "valid_from"),
    exclusive=("listing_id", "trading_group"),
    without_end=lambda r: replace(r, valid_to=None),
)
CALENDAR_KINDS: Final = (CALENDAR, SESSION, CLOSING_RULE, GROUP_MEMBER)


def _content(revision: Revision[Session]) -> tuple[object, ...]:
    """What a revision says, without the calendar version that brought it."""
    record = replace(revision.record, calendar_version=1)
    return record, revision.times.available_at, revision.times.availability_rule


def _of_version(revisions: Sequence[Revision[Session]], version: int) -> list[Revision[Session]]:
    versions = [
        r.record.calendar_version for r in revisions if r.record.calendar_version <= version
    ]
    return [r for r in revisions if versions and r.record.calendar_version == max(versions)]


class Calendars:
    """Calendars, closing-price rules and group memberships of one unit of work."""

    def __init__(self, store: FactStore, recorder: Recorder) -> None:
        self._store = store
        self._recorder = recorder

    # -- writing
    def publish(self, compiled: CompiledCalendar) -> int:
        """Store a compiled calendar as the next version; return the days it changed."""
        version = compiled.version
        before = self.versions(version.calendar_id)
        if version.version != len(before) + 1:
            raise ConflictError(
                f"the next version of {version.calendar_id} is {len(before) + 1}, "
                f"not {version.version}",
                details={"reason": "version_order"},
            )
        stored = {
            day: _of_version(group, version.version)
            for (_, day), group in by_key(
                SESSION, self._store.history(SESSION, calendar_id=version.calendar_id)
            ).items()
        }
        removed = sorted(str(day) for day in stored.keys() - compiled.days.keys())
        if removed:
            raise ConflictError(
                "a new version keeps every stored day; mark it closed instead",
                details={"reason": "missing_days", "first": removed[0]},
            )
        changed: list[Sequence[tuple[Session, FactTimes | None]]] = []
        for day, states in compiled.days.items():
            times = [
                self._recorder.modelled(day, state.available_at, state.rule) for state in states
            ]
            new = [
                Revision(state.record, 1, known) for state, known in zip(states, times, strict=True)
            ]
            if [_content(r) for r in new] != [_content(r) for r in stored.get(day, [])]:
                changed.append([(r.record, r.times) for r in new])
        self._store.append(CALENDAR, version, self._recorder.unknown(version.first_day))
        self._store.append_many(SESSION, changed, calendar_id=version.calendar_id)
        self._publish_rules(compiled)
        return len(changed)

    def _publish_rules(self, compiled: CompiledCalendar) -> None:
        stored = {r.record for r in latest(CLOSING_RULE, self._rules_history(compiled.version.mic))}
        for rule, starts, ends in compiled.rules:
            if rule in stored:
                continue
            start = self._recorder.modelled(rule.valid_from, starts.available_at, starts.rule)
            end = None
            if rule.valid_to is not None and ends is not None:
                end = self._recorder.modelled(rule.valid_to, ends.available_at, ends.rule)
            put_range(self._store, CLOSING_RULE, rule, start=start, end=end)

    def record_membership(
        self, membership: GroupMembership, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        return put_range(self._store, GROUP_MEMBER, membership, start=start, end=end)

    # -- reading
    def versions(self, calendar_id: str) -> tuple[CalendarVersion, ...]:
        """Every stored version, oldest first."""
        found = self._store.history(CALENDAR, calendar_id=calendar_id)
        return tuple(sorted((r.record for r in found), key=lambda v: v.version))

    def get(
        self, calendar_id: str, version: int | None = None, *, as_of: datetime | None = None
    ) -> VersionedCalendar:
        """One version, by default the newest; with ``as_of`` only what was public then."""
        versions = self.versions(calendar_id)
        wanted = len(versions) if version is None else version
        if not 1 <= wanted <= len(versions):
            raise NotFoundError(
                f"no version {wanted} of calendar {calendar_id}",
                details={"calendar_id": calendar_id, "version": str(wanted)},
            )
        days: list[Session] = []
        history = self._store.history(SESSION, calendar_id=calendar_id)
        for group in by_key(SESSION, history).values():
            revisions = _of_version(group, wanted)
            if as_of is None:
                found = revisions[-1] if revisions else None
            else:
                found = known_at(revisions, as_of)
            if found is not None:
                days.append(found.record)
        return VersionedCalendar(versions[wanted - 1], days, as_of)

    def calendar_as_of(self, calendar_id: str, as_of: datetime) -> VersionedCalendar:
        """The newest version, limited to what was publicly known at ``as_of``."""
        return self.get(calendar_id, as_of=as_of)

    def _rules_history(self, mic: str) -> tuple[Revision[ClosingRule], ...]:
        return self._store.history(CLOSING_RULE, mic=mic)

    def closing_rules(self, mic: str, *, as_of: datetime | None = None) -> ClosingPriceRules:
        """The closing-price rules of ``mic``, by default with everything stored."""
        members = self._store.history(GROUP_MEMBER)
        return ClosingPriceRules(
            mic,
            _records(CLOSING_RULE, self._rules_history(mic), as_of),
            _records(GROUP_MEMBER, members, as_of),
        )


def _records[T](
    kind: FactKind[T], revisions: Sequence[Revision[T]], as_of: datetime | None
) -> list[T]:
    if as_of is None:
        return [r.record for r in latest(kind, revisions)]
    known = (known_at(group, as_of) for group in by_key(kind, revisions).values())
    return [r.record for r in known if r is not None]
