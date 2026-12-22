"""Compare QEQ's calendar seeds with ``exchange-calendars`` (P2-I04; P2-D13, AC-P2-05).

The library is a second opinion, never a source. It has no NSE calendar, so NSE is compared
with the library's BSE calendar. Every difference in sessions, opening and closing times
must be explained in ``configs/venues/library_differences.json``; an explanation without a
difference is an error too, so the list cannot go stale.

Usage::

    python tools/check_calendars.py

Exit status: 0 = every difference explained, 1 = not, 2 = a file cannot be read.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import exchange_calendars  # type: ignore[import-untyped]

from qeq.core.errors import QeqError
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.calendars.seeds import compile_seed, parse_seed

ROOT = Path(__file__).resolve().parent.parent
VENUES = ROOT / "configs" / "venues"
DIFFERENCES = "library_differences.json"

#: The library's calendar for each of QEQ's, and the last day it knows.
LIBRARY: Mapping[str, tuple[str, date]] = {
    "xnse": ("XBOM", date(2026, 12, 31)),
    "xbom": ("XBOM", date(2026, 12, 31)),
    "xnys": ("XNYS", date(2027, 12, 31)),
    "xnas": ("XNAS", date(2027, 12, 31)),
    "arcx": ("XNYS", date(2027, 12, 31)),
    "xase": ("XNYS", date(2027, 12, 31)),
    "bats": ("XNYS", date(2027, 12, 31)),
}

type Hours = Mapping[date, tuple[datetime, datetime]]


@dataclass(frozen=True, slots=True)
class Difference:
    calendar: str
    day: date
    field: str
    ours: str
    library: str

    def __str__(self) -> str:
        return f"{self.calendar} {self.day} {self.field}: QEQ {self.ours}, library {self.library}"


def load(path: Path) -> VersionedCalendar:
    """The full calendar of one seed file."""
    seed, digest = parse_seed(path.read_bytes())
    compiled = compile_seed(seed, digest, "check")
    return VersionedCalendar(
        compiled.version, [states[-1].record for states in compiled.days.values()]
    )


def our_hours(calendar: VersionedCalendar, last: date) -> Hours:
    days = calendar.sessions(SessionDate(calendar.version.first_day), SessionDate(last))
    return {day.value: (calendar.session_open(day), calendar.session_close(day)) for day in days}


def library_hours(name: str, first: date, last: date) -> Hours:
    schedule: Any = exchange_calendars.get_calendar(
        name, start=first.isoformat(), end=last.isoformat()
    ).schedule
    return {
        row.Index.date(): (row.open.to_pydatetime(), row.close.to_pydatetime())
        for row in schedule.itertuples()
    }


def compare(name: str, ours: Hours, library: Hours) -> Iterator[Difference]:
    for day in sorted(ours.keys() | library.keys()):
        if day not in ours or day not in library:
            yield Difference(name, day, "session", str(day in ours), str(day in library))
            continue
        for index, field in enumerate(("open", "close")):
            a, b = ours[day][index], library[day][index]
            if a != b:
                yield Difference(name, day, field, a.isoformat(), b.isoformat())


def explains(entry: Mapping[str, Any], found: Difference) -> bool:
    if found.calendar not in entry["calendars"] or found.field != entry["field"]:
        return False
    day = found.day.isoformat()
    return day in entry["days"] if "days" in entry else bool(entry["from"] <= day <= entry["to"])


def report(
    differences: Sequence[Difference], explanations: Sequence[Mapping[str, Any]]
) -> tuple[list[str], int]:
    """Lines to print and the number of problems."""
    unexplained = [d for d in differences if not any(explains(e, d) for e in explanations)]
    lines = [f"unexplained: {found}" for found in unexplained]
    problems = len(unexplained)
    for entry in explanations:
        count = sum(explains(entry, found) for found in differences)
        lines.append(f"{count:4d} explained: {entry['explanation']}")
        if not count or any(
            not any(
                found.day.isoformat() == day and explains(entry, found) for found in differences
            )
            for day in entry.get("days", ())
        ):
            lines.append("     ... but it names a day that does not differ")
            problems += 1
    return lines, problems


def main(venues: Path = VENUES) -> int:
    try:
        explanations = json.loads((venues / DIFFERENCES).read_text(encoding="utf-8"))
        calendars = {name: load(venues / f"{name}.json") for name in LIBRARY}
    except (OSError, ValueError, QeqError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    differences: list[Difference] = []
    for name, calendar in calendars.items():
        library, last = LIBRARY[name]
        ours = our_hours(calendar, last)
        theirs = library_hours(library, calendar.version.first_day, last)
        found = list(compare(name, ours, theirs))
        print(f"{name}: {len(ours)} sessions, {library}: {len(theirs)}, {len(found)} differences")
        differences += found
    lines, problems = report(differences, explanations)
    print("\n".join(lines))
    print(f"{problems} unexplained difference(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
