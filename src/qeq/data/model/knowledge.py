"""The three times of a stored fact (P2-I02; P2-D04, ADR-0005).

=================  ======================================================  ==============
Time               Question it answers                                     Used for
=================  ======================================================  ==============
``event``          When did it happen, or from when does it apply?         Its place in time
``available_at``   When could anyone first have known it?                  Visibility at K
``recorded_at``    When did QEQ store it?                                  Audit only
=================  ======================================================  ==============

``event`` is a venue date or an instant. The two are never converted into each other
here: that needs a calendar. ``recorded_at`` comes only from the injected clock, through
:class:`Recorder`; no importer supplies it. Whether a fact is visible at a knowledge time
is decided in one place, :mod:`qeq.data.pit`, never here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from qeq.core.enums import AvailabilityClass
from qeq.core.ports import Clock
from qeq.core.serialization import Reader
from qeq.data.model._common import availability, fail, instant

__all__ = [
    "FactTimes",
    "Recorder",
    "end_of_day",
    "require_after_event",
    "rule_id",
    "start_of_day",
    "times_data",
    "times_from",
]

_RULE: Final = re.compile(r"[a-z][a-z0-9-]{0,63}/[1-9][0-9]{0,3}", re.ASCII)


def rule_id(value: object, path: str) -> str:
    """The name and version of an availability rule, for example ``day-end/1``."""
    if not isinstance(value, str) or not _RULE.fullmatch(value):
        raise fail(path, "a rule is 'name/version', such as 'day-end/1'", "invalid_rule")
    return value


@dataclass(frozen=True, slots=True)
class FactTimes:
    """The three times of one fact, and how ``available_at`` was found."""

    event: date | datetime
    available_at: datetime | None
    availability_class: AvailabilityClass
    availability_rule: str | None
    recorded_at: datetime

    def __post_init__(self) -> None:
        path = "times"
        event: object = self.event
        if isinstance(event, datetime):
            object.__setattr__(self, "event", instant(event, f"{path}.event"))
        elif type(event) is not date:
            raise fail(f"{path}.event", "event is a date or an instant", "invalid_event")
        known = availability(self.available_at, self.availability_class, path)
        object.__setattr__(self, "available_at", known)
        recorded = instant(self.recorded_at, f"{path}.recorded_at")
        object.__setattr__(self, "recorded_at", recorded)
        if self.availability_class is AvailabilityClass.MODELLED:
            rule_id(self.availability_rule, f"{path}.availability_rule")
        elif self.availability_rule is not None:
            raise fail(
                f"{path}.availability_rule",
                "only a modelled time names a rule",
                "unexpected_rule",
            )
        _check_observed(self)


def _check_observed(times: FactTimes) -> None:
    """QEQ cannot have observed something after it stored it. A modelled or reported time
    may be later than the record: a holiday of next year is stored today."""
    if (
        times.availability_class is AvailabilityClass.OBSERVED
        and times.available_at is not None
        and times.available_at > times.recorded_at
    ):
        raise fail(
            "times.available_at",
            "an observed fact is not available later than it was recorded",
            "observed_after_recorded",
        )


def require_after_event(times: FactTimes) -> FactTimes:
    """For bars, fixings and rates: never available before they happened.

    Corporate actions, listing changes and holidays are announced in advance, so this rule
    is not for them.
    """
    if not isinstance(times.event, datetime):
        raise fail("times.event", "a bar, fixing or rate has an event instant", "event_not_instant")
    if times.available_at is not None and times.available_at < times.event:
        raise fail("times.available_at", "available before the event", "available_before_event")
    return times


@dataclass(frozen=True, slots=True)
class Recorder:
    """Makes the times of facts that QEQ stores now. The only source of ``recorded_at``."""

    clock: Clock

    def observed(self, event: date | datetime, received_at: datetime) -> FactTimes:
        return FactTimes(event, received_at, AvailabilityClass.OBSERVED, None, self.clock.now())

    def reported(self, event: date | datetime, available_at: datetime) -> FactTimes:
        return FactTimes(
            event, available_at, AvailabilityClass.PROVIDER_REPORTED, None, self.clock.now()
        )

    def modelled(self, event: date | datetime, available_at: datetime, rule: str) -> FactTimes:
        return FactTimes(event, available_at, AvailabilityClass.MODELLED, rule, self.clock.now())

    def unknown(self, event: date | datetime) -> FactTimes:
        return FactTimes(event, None, AvailabilityClass.UNKNOWN, None, self.clock.now())


def start_of_day(day: date, zone: str) -> datetime:
    """The first instant of ``day`` in the IANA time zone ``zone``, in UTC."""
    if type(day) is not date:
        raise fail("day", "day is a date", "not_date")
    return instant(datetime.combine(day, time(), ZoneInfo(zone)), "day")


def end_of_day(day: date, zone: str) -> datetime:
    """The first instant after ``day`` in ``zone``: whatever was published on the day is
    known by then."""
    return start_of_day(day + timedelta(days=1), zone)


def times_data(times: FactTimes) -> dict[str, object]:
    """The canonical form of the times (ADR-0019)."""
    return {
        "availability_class": times.availability_class,
        "availability_rule": times.availability_rule,
        "available_at": times.available_at,
        "event": times.event,
        "event_is_instant": isinstance(times.event, datetime),
        "recorded_at": times.recorded_at,
    }


def times_from(fields: Mapping[str, Reader]) -> FactTimes:
    """Decode what :func:`times_data` wrote."""
    event = fields["event"]
    known, rule = fields["available_at"], fields["availability_rule"]
    return FactTimes(
        event=event.as_instant() if fields["event_is_instant"].as_bool() else event.as_date(),
        available_at=None if known.is_null() else known.as_instant(),
        availability_class=fields["availability_class"].as_enum(AvailabilityClass),
        availability_rule=None if rule.is_null() else rule.as_str(),
        recorded_at=fields["recorded_at"].as_instant(),
    )
