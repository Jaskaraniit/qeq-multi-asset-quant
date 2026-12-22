"""Executable model of the Phase 2 design rules (planning evidence for PR #17).

This is **not** production code and **not** acceptance evidence for any AC-P2 criterion.
It is a small, slow model of the rules in ``docs/phase2/``, used to show that they are
consistent and that rejected alternatives fail. Nothing in ``src/qeq`` imports it.

It models 11 of the 14 data canaries. DC-07, DC-08 and DC-09 concern concurrency, crashes
and altered files; they need the storage layer and are tested in P2-I07 and P2-I10.

Every snapshot ID below is a constant, so the Windows and Linux CI jobs must compute the
same value. All names, prices and dates of instruments are invented.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from fractions import Fraction
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.serialization import content_hash

NOW = datetime(2026, 12, 22, 12, tzinfo=UTC)
NEW_YORK = ZoneInfo("America/New_York")


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


# ------------------------------------------------------------------ the three times (P2-D04)


@dataclass(frozen=True, slots=True)
class Fact:
    """One revision of one fact. ``event`` is when it happened or takes effect,
    ``available_at`` when the public could know it, ``recorded_at`` when QEQ stored it."""

    key: str
    revision: int
    event: date
    available_at: datetime | None
    availability: str
    recorded_at: datetime
    value: str


def visible(facts: Iterable[Fact], key: str, k: datetime) -> Fact | None:
    """The selection rule of P2-D06: the latest vintage known at ``k``; within one
    vintage the highest revision. ``recorded_at`` plays no part."""
    known = [
        (f.available_at, f.revision, f)
        for f in facts
        if f.key == key and f.available_at is not None and f.available_at <= k
    ]
    return max(known, key=lambda item: item[:2])[2] if known else None


def highest_revision(facts: Iterable[Fact], key: str, k: datetime) -> Fact | None:
    """The rejected rule (DATA §5.1 as accepted in Phase 0)."""
    known = [
        f for f in facts if f.key == key and f.available_at is not None and f.available_at <= k
    ]
    return max(known, key=lambda f: f.revision) if known else None


def classify(event_close: datetime, receipt: datetime, window: timedelta) -> str:
    """DATA §5.2.1: only a contemporaneous receipt is an observation."""
    return "observed" if event_close <= receipt <= event_close + window else "modelled"


SPLIT = Fact(
    "split", 0, date(2015, 6, 10), utc(2015, 5, 20, 18, 30), "modelled", NOW, "2:1"
)  # announced 2015-05-20, effective 2015-06-10, loaded into QEQ in 2026


def test_dc_06_backfilled_split_is_visible_from_its_announcement() -> None:
    assert visible([SPLIT], "split", utc(2015, 5, 20, 18, 29)) is None
    assert visible([SPLIT], "split", utc(2015, 5, 20, 18, 30)) == SPLIT
    # Filtering by recorded_at (DATA §8) would hide the split from every past decision.
    assert SPLIT.recorded_at > utc(2015, 12, 31)


def test_dc_03_history_loaded_today_is_never_observed() -> None:
    session = timedelta(days=1)
    assert classify(utc(2015, 3, 2, 21), NOW, session) == "modelled"
    assert classify(utc(2026, 12, 21, 21), utc(2026, 12, 22, 1), session) == "observed"


def test_dc_02_provider_correction_starts_at_its_receipt() -> None:
    day = date(2026, 3, 2)
    facts = [
        Fact("close", 0, day, utc(2026, 3, 3, 1), "observed", utc(2026, 3, 3, 1), "101.50"),
        Fact("close", 1, day, utc(2026, 7, 1, 1), "observed", utc(2026, 7, 1, 1), "101.05"),
    ]
    before, after = (
        visible(facts, "close", utc(2026, 6, 30)),
        visible(facts, "close", utc(2026, 7, 2)),
    )
    assert (before and before.value, after and after.value) == ("101.50", "101.05")
    assert {f.event for f in facts} == {day}  # a correction never moves the event


def test_mapping_correction_does_not_bring_back_an_older_vintage() -> None:
    day, t0, t1 = date(2026, 3, 2), utc(2026, 3, 3), utc(2026, 7, 1)
    facts = [
        Fact("volume", 0, day, t0, "observed", t0, "wrong unit"),
        Fact("volume", 1, day, t1, "observed", t1, "provider correction"),
        # QEQ fixes its own mapping of revision 0; the world knew this value at t0.
        Fact("volume", 2, day, t0, "observed", NOW, "right unit"),
    ]
    early, late = visible(facts, "volume", t0), visible(facts, "volume", NOW)
    assert (early and early.value, late and late.value) == ("right unit", "provider correction")
    rejected = highest_revision(facts, "volume", NOW)
    assert rejected is not None
    assert rejected.value == "right unit"  # stale value: the rule was wrong


instants = st.datetimes(datetime(2015, 1, 1), datetime(2026, 1, 1)).map(  # noqa: DTZ001
    lambda d: d.replace(tzinfo=UTC)
)


@given(st.lists(instants, max_size=6), st.lists(instants, max_size=6), instants)
def test_dc_01_later_facts_never_change_an_earlier_read(
    first: list[datetime], extra: list[datetime], k: datetime
) -> None:
    facts = [
        Fact("x", i, date(2015, 1, 1), a, "modelled", NOW, str(i)) for i, a in enumerate(first)
    ]
    later = [
        Fact("x", len(first) + i, date(2015, 1, 1), a, "modelled", NOW, "later")
        for i, a in enumerate(extra)
        if a > k
    ]
    assert visible(facts + later, "x", k) == visible(facts, "x", k)


# ------------------------------------------- effective ranges of reference data (P2-D04, D07)


@dataclass(frozen=True, slots=True)
class Range:
    """One revision of an identifier's validity ``[start, end)``."""

    instrument: str
    revision: int
    start: date
    end: date | None
    available_at: datetime

    def covers(self, day: date) -> bool:
        return self.start <= day and (self.end is None or day < self.end)


# Ticker "ABC": company A until 2021-07-01 (announced 2021-05-14), company B from 2022.
ABC = (
    Range("A", 1, date(2010, 1, 4), None, utc(2010, 1, 4)),
    Range("A", 2, date(2010, 1, 4), date(2021, 7, 1), utc(2021, 5, 14)),
    Range("B", 1, date(2022, 1, 3), None, utc(2021, 12, 20)),
)


def ranges_at(rows: Iterable[Range], k: datetime) -> dict[str, Range]:
    latest: dict[str, Range] = {}
    for row in sorted(rows, key=lambda r: (r.available_at, r.revision)):
        if row.available_at <= k:
            latest[row.instrument] = row
    return latest


def test_dc_11_future_delisting_is_not_visible() -> None:
    assert ranges_at(ABC, utc(2018, 6, 1))["A"].end is None
    assert ranges_at(ABC, utc(2021, 5, 14))["A"].end == date(2021, 7, 1)


def test_dc_10_reused_ticker_resolves_to_one_instrument_at_every_time() -> None:
    for k in (utc(2015, 1, 1), utc(2021, 6, 1), utc(2021, 12, 25), NOW):
        for day in (date(2015, 1, 5), date(2021, 6, 30), date(2021, 9, 1), date(2022, 1, 3)):
            owners = [i for i, row in ranges_at(ABC, k).items() if row.covers(day)]
            assert len(owners) <= 1
    now = ranges_at(ABC, NOW)
    assert (now["A"].covers(date(2015, 1, 5)), now["B"].covers(date(2015, 1, 5))) == (True, False)
    assert not any(row.covers(date(2021, 9, 1)) for row in now.values())  # unused: no guess


def test_range_constraint_must_not_cover_all_revisions() -> None:
    def overlap(rows: Sequence[Range]) -> bool:
        return any(
            a.instrument != b.instrument
            and (b.end is None or a.start < b.end)
            and (a.end is None or b.start < a.end)
            for i, a in enumerate(rows)
            for b in rows[i + 1 :]
        )

    assert overlap(ABC)  # a constraint on the history would refuse this valid data
    assert not overlap(list(ranges_at(ABC, NOW).values()))  # the current state is clean


# ----------------------------------------------- effective-dated market rules (P2-D12, D13)


@dataclass(frozen=True, slots=True)
class CloseRule:
    start: date
    end: date | None
    method: str
    until: time


# NSE stocks with futures and options, as described in P2-D13 (leads, not yet circulars).
CLOSE_RULES = (
    CloseRule(date(2015, 1, 1), date(2026, 8, 3), "average_last_30_min", time(15, 30)),
    CloseRule(date(2026, 8, 3), date(2026, 12, 7), "closing_auction", time(15, 35)),
    CloseRule(date(2026, 12, 7), None, "closing_auction", time(15, 40)),
)


def close_rule(rules: Sequence[CloseRule], day: date) -> CloseRule:
    found = [r for r in rules if r.start <= day and (r.end is None or day < r.end)]
    if len(found) != 1:
        raise LookupError(f"{len(found)} closing rules for {day}")
    return found[0]


@pytest.mark.parametrize(
    ("day", "method", "until"),
    [
        (date(2026, 7, 31), "average_last_30_min", time(15, 30)),
        (date(2026, 8, 3), "closing_auction", time(15, 35)),
        (date(2026, 12, 4), "closing_auction", time(15, 35)),
        (date(2026, 12, 7), "closing_auction", time(15, 40)),
    ],
)
def test_market_rules_apply_only_from_their_effective_date(
    day: date, method: str, until: time
) -> None:
    rule = close_rule(CLOSE_RULES, day)
    assert (rule.method, rule.until) == (method, until)


def test_a_date_without_a_rule_is_an_error_not_todays_rule() -> None:
    with pytest.raises(LookupError):
        close_rule(CLOSE_RULES, date(2014, 12, 31))


def test_dc_04_bar_on_an_unknown_session_is_rejected() -> None:
    sessions = {date(2024, 3, 1), date(2024, 3, 4)}
    rows = [("AAA", date(2024, 3, 1)), ("AAA", date(2024, 3, 2)), ("BBB", date(2024, 3, 2))]
    accepted = [r for r in rows if r[1] in sessions]
    rejected = [r for r in rows if r[1] not in sessions]
    assert len(accepted) + len(rejected) == len(rows)
    assert {day for _, day in rejected} == {date(2024, 3, 2)}  # one possible missing session


def bar_status(facts: Iterable[Fact], key: str, due: datetime, k: datetime) -> str:
    """The status uses the rule's due time and facts visible at ``k`` only (P2-D19)."""
    if visible(facts, key, k) is not None:
        return "PRESENT"
    return "NOT_YET_AVAILABLE" if k < due else "NO_OBSERVATION"


@pytest.mark.parametrize("day", [date(2026, 1, 15), date(2026, 7, 15)])  # winter and summer time
def test_dc_12_decision_before_publication_sees_no_bar(day: date) -> None:
    due = datetime.combine(day, time(20), tzinfo=NEW_YORK).astimezone(UTC)
    decision = datetime.combine(day, time(16, 30), tzinfo=NEW_YORK).astimezone(UTC)
    bar = Fact("bar", 0, day, due, "modelled", NOW, "50.00")
    assert bar_status([bar], "bar", due, decision) == "NOT_YET_AVAILABLE"
    assert bar_status([bar], "bar", due, due) == "PRESENT"
    # The status must not reveal whether a hidden value exists.
    assert bar_status([], "bar", due, decision) == bar_status([bar], "bar", due, decision)


# --------------------------------------------------------------- field semantics (P2-D11)


def register(fields: Mapping[str, str]) -> None:
    """Every field of ``bar_daily`` must be declared raw, one by one."""
    for name in ("open", "high", "low", "close", "volume"):
        if fields.get(name) != "raw":
            raise ValueError(name)


def test_dc_05_raw_prices_with_adjusted_volume_are_refused() -> None:
    fields = dict.fromkeys(("open", "high", "low", "close", "volume"), "raw")
    register(fields)
    with pytest.raises(ValueError, match="volume"):
        register(fields | {"volume": "split"})
    with pytest.raises(ValueError, match="high"):
        register({k: v for k, v in fields.items() if k != "high"})


# ------------------------------------------------------------------- adjustment (P2-D17)

SUPPORTED = {"split", "cash_dividend"}


def adjust(
    raw: Sequence[Decimal], actions: Sequence[tuple[int, str, Fraction]], method: str
) -> list[Fraction]:
    """Adjusted prices, exact. ``actions`` holds (index of the ex-date, type, amount)."""
    out = [Fraction(p) for p in raw]
    for index, kind, amount in actions:
        if kind not in SUPPORTED:
            raise ValueError(kind)
        if kind == "split":
            factor = 1 / amount
        elif method == "adj_split_dividend":
            previous = Fraction(raw[index - 1])
            factor = (previous - amount) / previous
        else:
            continue
        out[:index] = [p * factor for p in out[:index]]
    return out


def test_named_methods_leave_the_raw_observations_unchanged() -> None:
    raw = (Decimal(200), Decimal(100), Decimal(99))
    actions = [(1, "split", Fraction(2)), (2, "cash_dividend", Fraction(2))]
    assert adjust(raw, actions, "adj_split") == [100, 100, 99]
    assert adjust(raw, actions, "adj_split_dividend") == [98, 98, 99]
    assert raw == (Decimal(200), Decimal(100), Decimal(99))
    assert adjust(raw, actions[::-1], "adj_split_dividend") == [98, 98, 99]


def test_dividend_adjusted_price_is_not_a_total_return() -> None:
    before, dividend, after = Decimal(100), Fraction(2), Decimal(99)
    p0, p1 = adjust((before, after), [(1, "cash_dividend", dividend)], "adj_split_dividend")
    holder_keeps_cash = (Fraction(after) + dividend) / Fraction(before) - 1
    assert p1 / p0 - 1 == Fraction(1, 98)  # 1.0204 %
    assert holder_keeps_cash == Fraction(1, 100)  # 1.0000 %
    # It equals one specific policy: reinvest the gross dividend at (previous close - D).
    shares = 1 + dividend / (Fraction(before) - dividend)
    assert shares * Fraction(after) / Fraction(before) - 1 == p1 / p0 - 1


def test_dc_13_rights_issue_stops_the_derivation() -> None:
    with pytest.raises(ValueError, match="rights"):
        adjust((Decimal(10), Decimal(9)), [(1, "rights", Fraction(1))], "adj_split")


# ------------------------------------------------------------------- universes (P2-D18)


def test_dc_14_todays_listings_are_not_a_historical_universe() -> None:
    traded_2018 = {"A", "B", "C"}  # C was delisted in 2021
    listed_today = {"A", "B"}
    expected_sessions, archived_sessions = 245, 245

    def completeness(members: set[str], archived: int) -> str:
        whole = archived == expected_sessions and members == traded_2018
        return "complete" if whole else "incomplete"

    assert completeness(traded_2018, archived_sessions) == "complete"
    assert completeness(listed_today, archived_sessions) == "incomplete"
    assert completeness(traded_2018, archived_sessions - 1) == "incomplete"
    assert traded_2018 - listed_today == {"C"}


# ---------------------------------------------------------- snapshot determinism (P2-D10)


@dataclass(frozen=True, slots=True)
class Row:
    listing: str
    session: date
    close: Decimal
    available_at: datetime
    revision: int = 0
    # Lineage: stored next to the snapshot, never part of its ID.
    batch: str = "b1"
    recorded_at: datetime = NOW


def row_content(row: Row) -> dict[str, object]:
    return {
        "listing": row.listing,
        "session": row.session,
        "close": row.close,
        "available_at": row.available_at,
        "revision": row.revision,
    }


def partition_hash(rows: Iterable[Row]) -> str:
    ordered = sorted(rows, key=lambda r: (r.listing, r.session, r.revision))
    return content_hash([row_content(r) for r in ordered])


RAW_FILES = ("raw-file-1", "raw-file-2")


def snapshot_id(
    files: Iterable[Sequence[Row]],
    *,
    raw: Iterable[str] = RAW_FILES,
    rules: str = "rules-1",
    completeness: str = "incomplete",
) -> str:
    partitions: dict[str, list[Row]] = {}
    for file in files:
        for row in file:
            partitions.setdefault(str(row.session.year), []).append(row)
    manifest = {
        "partitions": {f"y{year}": partition_hash(rows) for year, rows in partitions.items()},
        "raw": sorted(raw),
        "rules": rules,
        "completeness": completeness,
    }
    return content_hash(manifest)


ROWS = tuple(
    Row(name, date(year, 3, day), Decimal(price), utc(year, 3, day, 23))
    for name, year, day, price in (
        ("A", 2024, 1, "10.10"),
        ("A", 2024, 4, "10.20"),
        ("B", 2024, 1, "7.05"),
        ("A", 2025, 3, "11.00"),
        ("B", 2025, 3, "6.95"),
    )
)
# Computed separately from hand-typed canonical JSON with hashlib, not with this model.
EXPECTED_ID = "f4ca88d7f49e152e1258c7109604a0552a38915ba5856e4d91e765b6e2b8f4ca"


def test_snapshot_id_is_the_same_on_every_platform() -> None:
    assert snapshot_id([ROWS]) == EXPECTED_ID


@given(st.permutations(ROWS), st.integers(0, len(ROWS)))
def test_snapshot_id_ignores_order_and_batching(rows: list[Row], cut: int) -> None:
    second = [replace(r, batch="b2", recorded_at=NOW + timedelta(days=9)) for r in rows[cut:]]
    assert snapshot_id([rows[:cut], second], raw=reversed(RAW_FILES)) == EXPECTED_ID


def test_hashing_file_by_file_would_depend_on_batching() -> None:
    def rejected(files: Iterable[Sequence[Row]]) -> str:
        return content_hash(sorted(partition_hash(f) for f in files if f))

    assert rejected([ROWS]) != rejected([ROWS[:2], ROWS[2:]])


@pytest.mark.parametrize(
    "changed",
    [
        replace(ROWS[0], close=Decimal("10.11")),
        replace(ROWS[0], available_at=ROWS[0].available_at + timedelta(microseconds=1)),
        replace(ROWS[0], revision=1),
        replace(ROWS[0], listing="C"),
        replace(ROWS[0], session=date(2024, 3, 5)),
    ],
)
def test_snapshot_id_changes_with_any_content(changed: Row) -> None:
    assert snapshot_id([(changed, *ROWS[1:])]) != EXPECTED_ID


def test_snapshot_id_changes_with_rules_sources_and_labels() -> None:
    assert snapshot_id([ROWS], rules="rules-2") != EXPECTED_ID
    assert snapshot_id([ROWS], raw=("raw-file-1",)) != EXPECTED_ID
    assert snapshot_id([ROWS], completeness="complete") != EXPECTED_ID


def test_a_reproducible_snapshot_can_still_be_wrong_and_incomplete() -> None:
    """Determinism says nothing about truth: wrong data rebuild to a stable ID too."""
    wrong = (replace(ROWS[0], close=Decimal("9999")), *ROWS[1:3])  # bad price, 2025 missing
    assert snapshot_id([wrong]) == snapshot_id([wrong[::-1]])
    assert snapshot_id([wrong]) != EXPECTED_ID
