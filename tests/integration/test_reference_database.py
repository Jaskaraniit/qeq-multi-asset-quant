"""What PostgreSQL itself enforces for reference data (P2-I03; P2-D07).

The adapter refuses bad data first, so these tests write through SQL or plant damage.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import pytest
import synthetic_specs
from db_support import OVERLAP, connect, refused, rows, run
from pg_stores import DATABASES, fresh_store
from sqlalchemy.engine import URL

from qeq.assets.instrument import Instrument, Listing
from qeq.core.calendar import ExchangeRef
from qeq.core.enums import AssetClass
from qeq.core.errors import ConflictError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.time import FixedClock
from qeq.data.model.knowledge import Recorder
from qeq.data.reference import REFERENCE_KINDS
from qeq.infra.db.facts import PostgresStore, fact_problems

CLOCK = FixedClock(datetime(2026, 12, 22, 9, 0, tzinfo=UTC))
A = InstrumentId(UUID("019b76da-a800-7000-8000-00000000000a"))
LA = ListingId(UUID("019b76da-a800-7000-8000-00000000001a"))
LISTING = Listing(
    LA, A, ExchangeRef("XNSE"), "ABC", synthetic_specs.equity(), date(2015, 1, 1), date(2021, 7, 1)
)
TIMES = Recorder(CLOCK).modelled(date(2015, 1, 1), datetime(2015, 1, 1, tzinfo=UTC), "day-start/1")
CHECK_VIOLATION = "23514"
FOREIGN_KEY = "23503"
NOT_NULL = "23502"


@pytest.fixture
def filled() -> tuple[PostgresStore, URL]:
    store = fresh_store(CLOCK)
    with store.unit_of_work() as unit:
        unit.instruments.put(Instrument(A, AssetClass.EQUITY, "Company A"))
        unit.listings.record(LISTING, start=TIMES, end=TIMES)
    server = DATABASES.server().url
    return store, server.set(database=store.engine.url.database)


def _problems(store: PostgresStore) -> list[str]:
    with store.unit_of_work() as unit:
        return [p for kind in REFERENCE_KINDS for p in fact_problems(unit, kind)]


def test_bytes_columns_and_current_state_agree(filled: tuple[PostgresStore, URL]) -> None:
    assert _problems(filled[0]) == []


@pytest.mark.parametrize(
    ("damage", "problem"),
    [
        ("UPDATE ref.listing SET symbol = 'XYZ' WHERE revision = 1", "typed column differs"),
        (
            "UPDATE ref.listing SET canonical = replace(encode(canonical, 'escape'), 'ABC', "
            "'ABD')::bytea WHERE revision = 1",
            "do not match their hash",
        ),
        ("UPDATE ref.listing_current SET symbol = 'XYZ'", "differs from the history"),
        ("DELETE FROM ref.listing WHERE revision = 1", "a revision is missing"),
        ("DELETE FROM ref.listing_current", "differs from the history"),
    ],
)
def test_planted_damage_is_found(
    filled: tuple[PostgresStore, URL], damage: str, problem: str
) -> None:
    store, admin_url = filled
    with connect(admin_url) as admin:  # a superuser can remove the protection on purpose
        run(admin, "ALTER TABLE ref.listing DISABLE TRIGGER append_only", damage)
        admin.commit()
    assert any(problem in found for found in _problems(store))


def test_the_database_refuses_overlapping_current_ranges(
    filled: tuple[PostgresStore, URL],
) -> None:
    other = "019b76da-a800-7000-8000-00000000001b"
    columns = [name for name in ("canonical", "content_hash", "event_date", "available_at")]
    copy = ", ".join(columns)
    with connect(filled[1]) as admin:
        run(
            admin,
            f"INSERT INTO ref.listing (listing_id, instrument_id, mic, symbol, valid_from, "
            f"revision, availability_class, availability_rule, recorded_at, {copy}) "
            f"SELECT '{other}', instrument_id, mic, symbol, '2020-01-01', 1, availability_class, "
            f"availability_rule, recorded_at, {copy} FROM ref.listing WHERE revision = 1",
        )
        insert = "INSERT INTO ref.listing_current VALUES ('{}', 'XNSE', 'ABC', '[{},)', 1)"
        assert refused(admin, insert.format(other, "2020-01-01")) == OVERLAP
        run(admin, insert.format(other, "2021-07-01"))


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"availability_class": "'unknown'"}, CHECK_VIOLATION),
        ({"available_at": "NULL"}, CHECK_VIOLATION),
        ({"availability_rule": "NULL"}, CHECK_VIOLATION),
        ({"availability_class": "'guessed'"}, CHECK_VIOLATION),
        (
            {
                "availability_class": "'observed'",
                "availability_rule": "NULL",
                "available_at": "recorded_at + interval '1 s'",
            },
            CHECK_VIOLATION,
        ),
        ({"event_date": "NULL"}, CHECK_VIOLATION),
        ({"event_at": "now()"}, CHECK_VIOLATION),
        ({"recorded_at": "NULL"}, NOT_NULL),
        ({"mic": "'XXXX'"}, FOREIGN_KEY),
        ({"instrument_id": f"'{LA}'"}, FOREIGN_KEY),
        ({"valid_to": "valid_from"}, CHECK_VIOLATION),
        ({"revision": "0"}, CHECK_VIOLATION),
    ],
)
def test_the_database_enforces_the_three_times(
    filled: tuple[PostgresStore, URL], change: dict[str, str], code: str
) -> None:
    with connect(filled[1]) as admin:
        names = [
            n
            for (n,) in rows(
                admin,
                "SELECT attname FROM pg_attribute WHERE attrelid = "
                "'ref.listing'::regclass AND attnum > 0 ORDER BY attnum",
            )
        ]
        values = [change.get(n, "9" if n == "revision" else n) for n in names]
        statement = (
            f"INSERT INTO ref.listing ({', '.join(names)}) "
            f"SELECT {', '.join(values)} FROM ref.listing WHERE revision = 1"
        )
        assert refused(admin, statement) == code


def test_a_conflict_in_the_database_is_a_conflict_error(
    filled: tuple[PostgresStore, URL], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even if the adapter's own check were missing, the database would refuse."""
    from qeq.infra.db import facts

    monkeypatch.setattr(facts, "check_exclusive", lambda *_: None)
    other = Listing(
        ListingId(UUID("019b76da-a800-7000-8000-00000000001b")),
        A,
        ExchangeRef("XNSE"),
        "ABC",
        synthetic_specs.equity(),
        date(2020, 1, 1),
    )
    unit: Any = filled[0].unit_of_work()
    with pytest.raises(ConflictError, match="overlapping"):
        unit.listings.put(other, TIMES)
    unit.rollback()


def test_the_seeded_reference_data(database: URL) -> None:
    with connect(database) as admin:
        assert rows(admin, "SELECT code, minor_units FROM ref.currency ORDER BY 1") == [
            ("INR", 2),
            ("USD", 2),
        ]
        assert {tuple(r) for r in rows(admin, "SELECT mic, timezone FROM ref.exchange")} == {
            ("XNSE", "Asia/Kolkata"),
            ("XBOM", "Asia/Kolkata"),
            *((mic, "America/New_York") for mic in ("XNYS", "XNAS", "ARCX", "XASE", "BATS")),
        }
