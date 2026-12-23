"""Fixings and rates: public time, age, corrections, conversion (P2-I15; AC-P2-17)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fixings import BILL, USDINR, fixing, import_values, rate, value, with_series
from loader import CASES_ROOT, GoldenCase, load_case
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import (
    ConflictError,
    CurrencyMismatchError,
    DataIntegrityError,
    DataValidationError,
    DomainValidationError,
    NotFoundError,
    StorageError,
)
from qeq.core.money import INR, USD, Currency, CurrencyKind, FxRate, Money, Rounding
from qeq.data.curated import CURATED_FILE
from qeq.data.fx.reader import Fixing, RateObservation, convert, cross
from qeq.data.fx.series import SERIES_KINDS
from qeq.data.model.bar_table import Cause, RowStatus
from qeq.data.model.batch import BatchState
from qeq.data.model.rates import SeriesUnit, StoredValue, ValueTable
from qeq.infra.db.facts import fact_problems

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
NOW = utc("2026-12-22T09:00:00")
WEEK = timedelta(days=7)
EUR = Currency("EUR", CurrencyKind.ISO4217, 2)
CURRENCIES = {"USD": USD, "INR": INR, "EUR": EUR}
CASES = [load_case(p) for p in sorted((CASES_ROOT / "fx").glob("*.json"))]


@pytest.fixture(params=sorted(STORES))
def pipeline(request: pytest.FixtureRequest, tmp_path: Path) -> Pipeline:
    return with_series(Pipeline(tmp_path, NOW, STORES[request.param]))


# ------------------------------------------------------------------------------ public time


def test_a_fixing_is_invisible_until_it_is_published(pipeline: Pipeline) -> None:
    rows = [value("2024-06-06", "83.25"), value("2024-06-07", "83.50")]
    assert import_values(pipeline, *rows).commit is not None
    published = utc("2024-06-07T08:00:00")  # 13:30 in India
    before = fixing(pipeline, as_of=published - timedelta(microseconds=1), max_age=WEEK)
    after = fixing(pipeline, as_of=published, max_age=WEEK)
    assert (str(before.rate.rate), before.day) == ("83.25", date(2024, 6, 6))
    assert (str(after.rate.rate), after.day) == ("83.5", date(2024, 6, 7))
    assert after.rate.as_of == utc("2024-06-07T07:30:00")  # the time of the fixing
    assert after.available_at == published
    assert after.availability_class is AvailabilityClass.MODELLED
    assert (after.rate.source, after.derived) == ("Synthetic fixing", False)
    with pipeline.store.unit_of_work() as unit:
        rows_ = pipeline.values.read(unit.curated.of_dataset("syn-fx")).rows()
    assert all(r.recorded_at >= NOW and r.availability_rule for r in rows_)


def test_a_weekend_is_bridged_only_within_the_stated_age(pipeline: Pipeline) -> None:
    import_values(pipeline, value("2024-06-07", "83.50"))  # a Friday
    monday = utc("2024-06-10T06:00:00")
    assert fixing(pipeline, as_of=monday, max_age=timedelta(days=3)).day == date(2024, 6, 7)
    with pytest.raises(DataValidationError) as caught:
        fixing(pipeline, as_of=monday, max_age=timedelta(days=2))
    assert caught.value.details["reason"] == "stale"
    with pytest.raises(DataValidationError):
        fixing(pipeline, as_of=monday, max_age=timedelta(days=-1))
    with pytest.raises(NotFoundError) as missing:
        fixing(pipeline, as_of=utc("2024-06-01T00:00:00"), max_age=WEEK)
    assert missing.value.details["reason"] == "no_value"


def test_the_other_direction_is_not_found(pipeline: Pipeline) -> None:
    import_values(pipeline, value("2024-06-07", "83.50"))
    with pytest.raises(NotFoundError) as caught:
        fixing(pipeline, base="INR", quote="USD", as_of=NOW, max_age=WEEK)
    assert caught.value.details["reason"] == "no_series"


def test_a_corrected_fixing_counts_from_its_receipt(pipeline: Pipeline) -> None:
    import_values(pipeline, value("2024-06-07", "83.50"))
    received = utc("2026-12-23T09:00:00")
    changed = import_values(pipeline, value("2024-06-07", "83.55"), at=received)
    assert changed.commit is not None
    assert changed.commit.corrected == 1
    old = timedelta(days=5000)
    assert str(fixing(pipeline, as_of=received, max_age=old).rate.rate) == "83.5"
    later = received + timedelta(seconds=1)
    assert str(fixing(pipeline, as_of=later, max_age=old).rate.rate) == "83.55"
    # The same value again changes nothing; a withdrawn day is passed over from then on.
    again = import_values(
        pipeline, value("2024-06-07", "83.55"), value("2024-06-06", "83.25"), at=later
    )
    assert again.commit is not None
    assert (again.commit.unchanged, again.commit.first) == (1, 1)
    gone = import_values(
        pipeline,
        value("2024-06-07", "", withdrawn="yes"),
        at=utc("2026-12-24T09:00:00"),
    )
    assert gone.commit is not None
    assert gone.commit.withdrawn == 1
    now = fixing(pipeline, as_of=utc("2026-12-25T00:00:00"), max_age=old)
    assert (now.day, str(now.rate.rate)) == (date(2024, 6, 6), "83.25")
    assert pipeline.data.verify() == []


def test_a_fixing_received_at_once_is_observed(tmp_path: Path) -> None:
    at = utc("2024-06-07T07:45:00")
    pipeline = with_series(Pipeline(tmp_path, at))
    import_values(pipeline, value("2024-06-07", "83.50"))
    found = fixing(pipeline, as_of=at + timedelta(seconds=1), max_age=WEEK)
    assert found.availability_class is AvailabilityClass.OBSERVED


def test_rates_keep_their_unit_and_may_be_negative(pipeline: Pipeline) -> None:
    import_values(
        pipeline,
        value("2024-06-06", "7.12", "syn-bill"),
        value("2024-06-07", "-0.35", "syn-bill"),
        dataset="syn-rates",
    )
    # Nobody says when it is published: it counts from the end of the day, 18:30 UTC.
    end = utc("2024-06-07T18:30:00")
    before = rate(pipeline, as_of=end - timedelta(microseconds=1), max_age=WEEK)
    after = rate(pipeline, as_of=end, max_age=WEEK)
    assert (str(before.value), before.unit, str(before.fraction)) == (
        "7.12",
        SeriesUnit.PERCENT,
        "0.0712",
    )
    assert (after.value, after.fraction) == (Decimal("-0.35"), Decimal("-0.0035"))
    assert (after.series.day_count, after.series.tenor_days) == (BILL.day_count, 91)
    for series in ("syn-usdinr", "nothing"):
        with pytest.raises(NotFoundError):
            rate(pipeline, series, as_of=end, max_age=WEEK)


def test_a_publication_on_another_day(tmp_path: Path) -> None:
    pipeline = with_series(Pipeline(tmp_path, NOW))
    late = value("2024-06-07", "83.50", published_on="2024-06-10")
    import_values(pipeline, late)
    at = utc("2024-06-10T08:00:00")
    with pytest.raises(NotFoundError):
        fixing(pipeline, as_of=at - timedelta(microseconds=1), max_age=WEEK)
    assert fixing(pipeline, as_of=at, max_age=WEEK).available_at == at


@pytest.mark.parametrize(
    ("rows", "why"),
    [
        ([value("2024-06-07", "1", "nothing")], "N01/1: no series nothing"),
        ([value("2024-06-07", "1", "syn-bill")], "N01/1: syn-bill belongs to another dataset"),
        ([value("2024-06-07", "")], "V01/1: a value, or withdrawn, and not both"),
        ([value("2024-06-07", "1", withdrawn="yes")], "V01/1: a value, or withdrawn"),
        ([value("2024-06-07", "", withdrawn="yes")], "V01/1: nothing is stored"),
        ([value("2024-06-07", "0")], "V03/1: an exchange rate is greater than zero"),
        ([value("2024-06-07", "-1")], "V03/1: an exchange rate is greater than zero"),
        ([value("2024-06-07", "1.0000000000001")], "V01/1: the value has more digits"),
        ([value("2026-12-23", "1")], "V04/1: fixed after the receipt"),
        (
            [value("2024-06-07", "1", published_on="2024-06-06")],
            "V01/1: published before it was fixed",
        ),
        ([value("2024-06-07", "1"), value("2024-06-07", "1")], "V05/1: the file has this day"),
    ],
)
def test_records_that_are_refused(tmp_path: Path, rows: list[dict[str, str]], why: str) -> None:
    pipeline = with_series(Pipeline(tmp_path, NOW))
    result = import_values(pipeline, *rows)
    assert result.state is BatchState.QUARANTINED
    with pipeline.store.unit_of_work() as unit:
        finding = unit.quality.rejections(result.batch_id)[0].findings[0]
        assert unit.curated.all() == ()
    assert f"{finding.rule}: {finding.reason}".startswith(why)


# ------------------------------------------------------------------------------- conversion


def made(terms: dict[str, str], day: int = 7) -> Fixing:
    at = datetime(2024, 6, day, 7, 30, tzinfo=UTC)
    base, quote = CURRENCIES[terms["base"]], CURRENCIES[terms["quote"]]
    rate_ = FxRate(base, quote, Decimal(terms["rate"]), "x", at)
    known = at + timedelta(minutes=30)
    return Fixing(rate_, at.date(), known, AvailabilityClass.MODELLED, "syn-fx", "s")


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_golden_case(case: GoldenCase) -> None:
    given: Any = case.inputs
    wanted: Any = case.expected
    if "unit" in given:
        unit = SeriesUnit(given["unit"])
        at = datetime(2024, 6, 7, tzinfo=UTC)
        found = RateObservation(
            replace(BILL, unit=unit),
            at.date(),
            Decimal(given["value"]),
            unit,
            at,
            AvailabilityClass.MODELLED,
        )
        assert str(found.fraction) == wanted["fraction"]
        return
    rounding = Rounding(given["rounding"])
    rates = [made(r) for r in given["rates"]]
    fixing_ = rates[0]
    if given.get("step") == "invert":
        fixing_ = fixing_.inverted(rounding=rounding)
    elif given.get("step") == "cross":
        fixing_ = cross(*rates, rounding=rounding)
        assert fixing_.rate.rate == Decimal(wanted["rate"])
        assert fixing_.inputs == tuple(rates)
    money = Money(given["money"][0], CURRENCIES[given["money"][1]])
    if "error" in wanted:
        with pytest.raises(CurrencyMismatchError):
            convert(money, fixing_, rounding=rounding)
        return
    result = convert(money, fixing_, rounding=rounding)
    assert [str(result.money.amount), result.money.currency.code] == wanted["money"]
    assert (result.original, result.fixing) == (money, fixing_)
    assert result.fixing.derived is wanted["derived"]


def test_money_is_not_converted_without_a_named_fixing() -> None:
    call: Any = convert
    with pytest.raises(TypeError, match="fixing"):
        call(Money("1", USD), rounding=Rounding.HALF_EVEN)


def test_a_cross_rate_needs_a_common_currency() -> None:
    dollar = made({"base": "USD", "quote": "INR", "rate": "83.25"})
    back = made({"base": "INR", "quote": "USD", "rate": "0.012"})
    euro = made({"base": "EUR", "quote": "USD", "rate": "1.1"}, day=6)
    for one, two in ((dollar, euro), (dollar, back)):
        with pytest.raises(DataValidationError):
            cross(one, two, rounding=Rounding.HALF_EVEN)
    # It is as old as its older part, and known when the later one was.
    found = cross(euro, dollar, rounding=Rounding.HALF_EVEN)
    assert (found.day, found.available_at) == (euro.day, dollar.available_at)


# --------------------------------------------------------------------- definitions and rows


@pytest.mark.parametrize(
    "change",
    [
        {"version": 0},
        {"kind": "fx_fixing"},
        {"unit": SeriesUnit.PERCENT},
        {"base": None},
        {"currency": "INR"},
        {"quote": "USD"},
        {"quote": "inr"},
        {"zone": "Mars/Base"},
        {"fixed_at": "25:00"},
        {"published_at": "12:59"},
        {"published_at": None, "published_days_after": 1},
        {"published_days_after": 40},
        {"source": " "},
    ],
)
def test_a_fixing_series_checks_itself(change: dict[str, Any]) -> None:
    given: Any = USDINR
    with pytest.raises(DomainValidationError):
        replace(given, **change)


@pytest.mark.parametrize(
    "change", [{"day_count": "act_365"}, {"compounded": 1}, {"tenor_days": 0}, {"tenor_days": None}]
)
def test_a_rate_series_checks_itself(change: dict[str, Any]) -> None:
    given: Any = BILL
    with pytest.raises(DomainValidationError):
        replace(given, **change)


def test_the_meaning_of_a_series_cannot_change(pipeline: Pipeline) -> None:
    with pipeline.store.unit_of_work() as unit:
        with pytest.raises(ConflictError):
            unit.series.define(USDINR)  # version 1 is stored
        with pytest.raises(ConflictError) as caught:
            unit.series.define(replace(BILL, version=2, unit=SeriesUnit.FRACTION))
        assert caught.value.details["field"] == "unit"
        moved = replace(USDINR, version=2, published_at="14:00")
        unit.series.define(moved)
        assert unit.series.get("syn-usdinr") == moved


GOOD = StoredValue(
    "s",
    date(2024, 6, 7),
    0,
    RowStatus.ACTIVE,
    Cause.FIRST,
    Decimal("83.25"),
    utc("2024-06-07T07:30:00"),
    utc("2024-06-07T08:00:00"),
    AvailabilityClass.MODELLED,
    "x/1",
    0,
    "b-1",
    NOW,
)


@pytest.mark.parametrize(
    "change",
    [
        {"value": 83.25},
        {"value": None},
        {"value": Decimal("1.0000000000001")},
        {"status": RowStatus.WITHDRAWN},
        {"revision": 1},
        {"available_at": utc("2024-06-07T07:00:00")},
    ],
)
def test_a_stored_value_checks_itself(change: dict[str, Any]) -> None:
    given: Any = GOOD
    with pytest.raises((DataValidationError, DomainValidationError)):
        ValueTable.from_rows([replace(given, **change)])


def test_files_of_values_are_checked_like_files_of_bars(tmp_path: Path) -> None:
    pipeline = with_series(Pipeline(tmp_path, NOW))
    import_values(pipeline, value("2024-06-07", "83.50"))
    with pipeline.store.unit_of_work() as unit:
        (file,) = unit.curated.of_dataset("syn-fx")
    assert file.path.startswith("curated/observation/syn-fx/venue=xxxx/year=2024/")
    with pytest.raises(StorageError):
        pipeline.values.write(file.partition, "b-2", ValueTable.from_rows([]))
    twice = ValueTable.from_rows([GOOD, GOOD])
    with pytest.raises(DataIntegrityError):
        twice.require_unique()
    path = tmp_path / file.path
    path.chmod(0o644)
    path.write_bytes(path.read_bytes()[:-1] + b"x")
    assert "changed on disk" in pipeline.data.verify()[0]
    with pytest.raises(DataIntegrityError):
        fixing(pipeline, as_of=NOW, max_age=timedelta(days=5000))


@pytest.mark.parametrize("database", ["postgresql"])
def test_columns_agree_with_the_records(database: str, tmp_path: Path) -> None:
    pipeline = with_series(Pipeline(tmp_path, NOW, fresh_store))
    with pipeline.store.unit_of_work() as unit:
        assert [p for kind in SERIES_KINDS for p in fact_problems(unit, kind)] == []


def test_verify_names_a_file_of_an_unknown_kind(tmp_path: Path) -> None:
    pipeline = with_series(Pipeline(tmp_path, NOW))
    import_values(pipeline, value("2024-06-07", "83.50"))
    with pipeline.store.unit_of_work() as unit:
        (file,) = unit.curated.of_dataset("syn-fx")
        strange = replace(file, path=file.path.replace("observation", "something"))
        unit.append(CURATED_FILE, strange)
    assert pipeline.data.verify() == [f"{strange.path}: files of an unknown kind"]
