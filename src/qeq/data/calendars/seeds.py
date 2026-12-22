"""Calendar seed files (``configs/venues/*.json``) and their compilation (P2-I04; P2-D13).

A seed file states, for one venue: the documents it cites, the regular and half-day hours
with their effective ranges, the holidays of each year, single exceptions, and the
closing-price rules. :func:`compile_seed` turns it into one record per day, with the
instants computed and the moment from which the public knew each state:

* an entry that cites a dated document was known when that day ended at the venue
  (rule ``document-day-end/1``);
* an entry without one was known when the day it concerns began (``day-start/1``). This is
  late rather than early, so an undocumented announcement never leaks into the past.

A later announcement gives the day a second revision: the first one stays, because it is
what a decision at that time had to work with.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from itertools import pairwise
from typing import Annotated, Final, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from qeq.core.errors import DataValidationError
from qeq.core.time import SessionDate, utc_instant
from qeq.data.model.knowledge import end_of_day, start_of_day
from qeq.data.model.sessions import (
    CalendarVersion,
    ClosingMethod,
    ClosingRule,
    Document,
    Phase,
    PhaseName,
    RuleScope,
    Session,
    SessionKind,
    SourceStatus,
    YearStatus,
)

__all__ = ["DATED", "UNDATED", "CompiledCalendar", "Known", "Seed", "compile_seed", "parse_seed"]

DATED: Final = "document-day-end/1"
UNDATED: Final = "day-start/1"
_SATURDAY: Final = 5

type _Clock = Annotated[str, Field(pattern=r"^(prev )?([01]\d|2[0-3]):[0-5]\d$")]
#: Name, opening and closing time at the venue. ``prev 21:00`` is the evening before.
type _Phases = tuple[tuple[PhaseName, _Clock, _Clock], ...]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Document(_Model):
    title: str
    url: str
    published: date | None


class _Entry(_Model):
    #: The cited document, or ``None`` exactly if the entry is unverified.
    source: str | None
    status: SourceStatus
    note: str | None = None


class _Schedule(_Entry):
    effective_from: date
    effective_to: date | None
    regular: _Phases
    half_day: _Phases | None


class _Year(_Entry):
    year: int
    closed: dict[date, str]
    half_days: dict[date, str]


class _Exception(_Entry):
    day: date
    kind: SessionKind
    name: str
    #: The day's own hours, or the schedule's regular hours. ``None`` for a closed day.
    hours: _Phases | Literal["regular"] | None


class _Rule(_Entry):
    scope: RuleScope
    group: str
    effective_from: date
    effective_to: date | None
    method: ClosingMethod


class Seed(_Model):
    calendar_id: str
    version: int
    mic: str
    zone: str
    first_day: date
    last_day: date
    documents: dict[str, _Document]
    schedules: tuple[_Schedule, ...]
    years: tuple[_Year, ...]
    exceptions: tuple[_Exception, ...]
    closing_rules: tuple[_Rule, ...]


@dataclass(frozen=True, slots=True)
class Known[T]:
    """A record and the moment from which the public knew it."""

    record: T
    available_at: datetime
    rule: str


@dataclass(frozen=True, slots=True)
class CompiledCalendar:
    version: CalendarVersion
    #: For each day, its states in the order in which they became known.
    days: Mapping[date, tuple[Known[Session], ...]]
    #: Each rule with the moments at which its start and its end became known.
    rules: tuple[tuple[ClosingRule, Known[None], Known[None] | None], ...]


def _bad(message: str, reason: str) -> DataValidationError:
    return DataValidationError(f"calendar seed: {message}", details={"reason": reason})


def parse_seed(data: bytes) -> tuple[Seed, str]:
    """The checked seed and the SHA-256 of its bytes."""
    try:
        seed = Seed.model_validate_json(data)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise _bad(f"{where}: {first['msg']}", "invalid_seed") from None
    _check(seed)
    return seed, sha256(data).hexdigest()


def _check(seed: Seed) -> None:
    entries: tuple[_Entry, ...] = (
        *seed.schedules,
        *seed.years,
        *seed.exceptions,
        *seed.closing_rules,
    )
    for entry in entries:
        if entry.source is not None and entry.source not in seed.documents:
            raise _bad(f"unknown document {entry.source!r}", "unknown_document")
        if (entry.source is None) != (entry.status is SourceStatus.UNVERIFIED):
            raise _bad("an entry cites a document exactly if it is not unverified", "source_status")
    schedules = seed.schedules
    if not schedules or schedules[0].effective_from > seed.first_day:
        raise _bad("no schedule covers the first day", "no_schedule")
    for one, two in pairwise(schedules):
        if one.effective_to != two.effective_from:
            raise _bad("schedules follow each other without gap or overlap", "schedule_gap")
    last = schedules[-1].effective_to
    if last is not None and last <= seed.last_day:
        raise _bad("no schedule covers the last day", "no_schedule")
    if len({entry.day for entry in seed.exceptions}) != len(seed.exceptions):
        raise _bad("one exception per day", "duplicate_day")
    for listed in seed.years:
        days = (*listed.closed, *listed.half_days)
        if any(day.year != listed.year or day.weekday() >= _SATURDAY for day in days):
            raise _bad(f"{listed.year}: a listed day is a weekday of its year", "listed_day")
        if listed.closed.keys() & listed.half_days.keys():
            raise _bad(f"{listed.year}: a day is closed and a half day", "duplicate_day")


class _Compiler:
    def __init__(self, seed: Seed, tzdata: str) -> None:
        self.seed = seed
        self.zone = ZoneInfo(seed.zone)
        self.tzdata = tzdata
        self.years = {entry.year: entry for entry in seed.years}
        self.exceptions = {entry.day: entry for entry in seed.exceptions}

    def known(self, source: str | None, concerns: date) -> Known[None]:
        published = None if source is None else self.seed.documents[source].published
        if published is None:
            return Known(None, start_of_day(concerns, self.seed.zone), UNDATED)
        return Known(None, end_of_day(published, self.seed.zone), DATED)

    def instant(self, day: date, clock: str) -> datetime:
        if clock.startswith("prev "):
            day -= timedelta(days=1)
        local = datetime.combine(day, time.fromisoformat(clock[-5:]), self.zone)
        return utc_instant(local)

    def phases(self, day: date, phases: _Phases) -> tuple[Phase, ...]:
        return tuple(
            Phase(name, self.instant(day, opens), self.instant(day, closes))
            for name, opens, closes in phases
        )

    def schedule(self, day: date, at: datetime) -> _Schedule | None:
        """The schedule for ``day`` as announced by ``at``: the latest one that starts by
        then. Before a change is announced, the old hours are the expected ones."""
        found = None
        for entry in self.seed.schedules:
            starts = max(entry.effective_from, self.seed.first_day)
            if entry.effective_from <= day and self.known(entry.source, starts).available_at <= at:
                found = entry
        return found

    def session(
        self,
        day: date,
        kind: SessionKind,
        name: str | None,
        entry: _Year | _Exception,
        hours: tuple[_Phases, SourceStatus] | None,
    ) -> Session:
        status = entry.status
        if hours is not None and hours[1] is SourceStatus.UNVERIFIED:
            status = min(status, SourceStatus.DAY_VERIFIED, key=_RANK.index)
        return Session(
            self.seed.calendar_id,
            self.seed.version,
            SessionDate(day),
            kind,
            () if hours is None else self.phases(day, hours[0]),
            name,
            entry.source,
            status,
        )

    def state(self, day: date, at: datetime) -> Session | None:
        """What was publicly known about ``day`` at ``at``."""
        schedule = self.schedule(day, at)
        single = self.exceptions.get(day)
        if single is not None and self.known(single.source, day).available_at <= at:
            if single.kind is SessionKind.CLOSED:
                return self.session(day, single.kind, single.name, single, None)
            if single.hours == "regular":
                return self._timed(day, single.kind, single.name, single, schedule)
            if single.hours is None:
                raise _bad(f"{day}: an open day needs hours", "no_hours")
            return self.session(
                day, single.kind, single.name, single, (single.hours, single.status)
            )
        listed = self.years[day.year]
        if day.weekday() >= _SATURDAY or self.known(listed.source, day).available_at > at:
            return None
        if day in listed.closed:
            return self.session(day, SessionKind.CLOSED, listed.closed[day], listed, None)
        half = listed.half_days.get(day)
        kind = SessionKind.REGULAR if half is None else SessionKind.HALF_DAY
        return self._timed(day, kind, half, listed, schedule)

    def _timed(
        self,
        day: date,
        kind: SessionKind,
        name: str | None,
        entry: _Year | _Exception,
        schedule: _Schedule | None,
    ) -> Session | None:
        if schedule is None:
            return None
        hours = schedule.half_day if kind is SessionKind.HALF_DAY else schedule.regular
        if hours is None:
            raise _bad(f"{day}: the schedule has no half-day hours", "no_hours")
        return self.session(day, kind, name, entry, (hours, schedule.status))

    def moments(self, day: date) -> list[Known[None]]:
        entries: list[Known[None]] = [self.known(self.years[day.year].source, day)]
        for item in self.seed.schedules:
            if item.effective_from <= day:
                starts = max(item.effective_from, self.seed.first_day)
                entries.append(self.known(item.source, starts))
        if day in self.exceptions:
            entries.append(self.known(self.exceptions[day].source, day))
        return sorted(entries, key=lambda known: known.available_at)

    def day(self, day: date) -> tuple[Known[Session], ...]:
        states: list[Known[Session]] = []
        for moment in self.moments(day):
            state = self.state(day, moment.available_at)
            if state is not None and (not states or states[-1].record != state):
                states.append(Known(state, moment.available_at, moment.rule))
        return tuple(states)


#: From well to badly documented; the weaker of two statuses counts.
_RANK: Final[Sequence[SourceStatus]] = (
    SourceStatus.UNVERIFIED,
    SourceStatus.DAY_VERIFIED,
    SourceStatus.VERIFIED,
)


def _days(seed: Seed) -> Iterator[date]:
    for ordinal in range(seed.first_day.toordinal(), seed.last_day.toordinal() + 1):
        yield date.fromordinal(ordinal)


def compile_seed(seed: Seed, seed_hash: str, tzdata: str) -> CompiledCalendar:
    """One record per weekday and per special session, with the moments they became known."""
    compiler = _Compiler(seed, tzdata)
    version = CalendarVersion(
        calendar_id=seed.calendar_id,
        version=seed.version,
        mic=seed.mic,
        zone=seed.zone,
        first_day=seed.first_day,
        last_day=seed.last_day,
        tzdata=tzdata,
        years=tuple(YearStatus(entry.year, entry.status) for entry in seed.years),
        documents=tuple(
            Document(name, item.title, item.url, item.published)
            for name, item in sorted(seed.documents.items())
        ),
        seed_hash=seed_hash,
    )
    days = {day: states for day in _days(seed) if (states := compiler.day(day))}
    rules = tuple(
        (
            ClosingRule(
                seed.mic,
                rule.scope,
                rule.group,
                rule.effective_from,
                rule.effective_to,
                rule.method,
                rule.source,
                rule.status,
            ),
            compiler.known(rule.source, rule.effective_from),
            None
            if rule.effective_to is None
            else compiler.known(_ends(seed, rule), rule.effective_to),
        )
        for rule in seed.closing_rules
    )
    return CompiledCalendar(version, days, rules)


def _ends(seed: Seed, rule: _Rule) -> str | None:
    """The document that announced the end of ``rule``: the source of what follows it."""
    following = [r for r in seed.closing_rules if r.effective_from == rule.effective_to]
    return following[0].source if following else None
