"""Two invented markets with invented companies (P2-I09; PHASE2_TEST_STRATEGY §4).

Listings and codes are recorded with the times at which they became public. Calendars are
the real seeds, cut to a short range. Files are CSV text in the layout of :data:`MAPPING`.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any
from uuid import UUID

import synthetic_datasets
import synthetic_specs

from qeq.assets.instrument import IdentifierScheme, Instrument, InstrumentIdentifier, Listing
from qeq.core.calendar import ExchangeRef
from qeq.core.enums import AssetClass
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.money import INR, USD
from qeq.core.ports import Clock
from qeq.data.calendars.seeds import CompiledCalendar, compile_seed, parse_seed
from qeq.data.model.bar_table import VALUES
from qeq.data.model.dataset import AvailabilityRule
from qeq.data.model.knowledge import FactTimes, Recorder, start_of_day
from qeq.data.model.reference import ProviderSymbol
from qeq.data.model.rows import FileFormat, FileMapping, MappedColumn

VENUES = Path(__file__).resolve().parents[3] / "configs" / "venues"
ZONES = {"XNSE": "Asia/Kolkata", "XNYS": "America/New_York"}
CURRENCY = {"XNSE": INR, "XNYS": USD}
COLUMNS = ("code", "session_date", "venue", "currency", *VALUES)
MAPPING = FileMapping(
    mapping_id="syn/1",
    format=FileFormat.CSV,
    columns=tuple(MappedColumn(name, name, Decimal(1)) for name in COLUMNS),
    ignored=("isin",),
    venue=None,
    currency=None,
    date_format="%Y-%m-%d",
    encoding="utf-8",
    delimiter=",",
)


@dataclass(frozen=True)
class Company:
    """One listing, from its first day up to, but not including, its last."""

    number: int
    code: str
    venue: str
    start: date = date(2015, 1, 1)
    end: date | None = None
    #: When the end was announced; ``None`` = on the day itself.
    end_announced: date | None = None
    isin: str | None = None

    @property
    def instrument_id(self) -> InstrumentId:
        return InstrumentId(UUID(f"019b76da-a800-7000-8000-{self.number + 0xA000:012x}"))

    @property
    def listing_id(self) -> ListingId:
        return ListingId(UUID(f"019b76da-a800-7000-8000-{self.number:012x}"))

    @property
    def listing(self) -> Listing:
        spec = replace(
            synthetic_specs.equity(),
            quote_currency=CURRENCY[self.venue],
            settlement=replace(synthetic_specs.equity().settlement, currency=CURRENCY[self.venue]),
        )
        return Listing(
            self.listing_id,
            self.instrument_id,
            ExchangeRef(self.venue),
            self.code,
            spec,
            self.start,
            self.end,
        )


ALPHA = Company(1, "ALPHA", "XNSE", isin="INE000000001")
BETA = Company(2, "BETA", "XNSE")
GAMMA = Company(3, "GAMMA", "XNYS")
COMPANIES = (ALPHA, BETA, GAMMA)


@cache
def calendar(
    name: str,
    first: date = date(2024, 1, 1),
    last: date = date(2024, 12, 31),
    without: tuple[date, ...] = (),
    version: int = 1,
) -> CompiledCalendar:
    """A real seed cut to a range, and without the named special sessions."""
    seed = json.loads((VENUES / f"{name}.json").read_text(encoding="utf-8"))
    dropped = {day.isoformat() for day in without}
    seed |= {
        "version": version,
        "first_day": first.isoformat(),
        "last_day": last.isoformat(),
        "years": [y for y in seed["years"] if first.year <= y["year"] <= last.year],
        "exceptions": [e for e in seed["exceptions"] if e["day"] not in dropped],
    }
    parsed, digest = parse_seed(json.dumps(seed).encode())
    return compile_seed(parsed, digest, "2026.6")


def at(recorder: Recorder, venue: str, applies: date, announced: date | None = None) -> FactTimes:
    known = start_of_day(announced or applies, ZONES[venue])
    return recorder.modelled(applies, known, "day-start/1")


def list_company(unit: Any, clock: Clock, company: Company) -> None:
    """Store instrument, listing, code and ISIN with their public times."""
    recorder = Recorder(clock)
    start = at(recorder, company.venue, company.start)
    end = (
        None
        if company.end is None
        else at(recorder, company.venue, company.end, company.end_announced)
    )
    if unit.instruments.find(company.instrument_id) is None:
        unit.instruments.put(
            Instrument(company.instrument_id, AssetClass.EQUITY, f"Company {company.number}"), start
        )
    unit.listings.record(company.listing, start=start, end=end)
    symbol = ProviderSymbol(
        "synthetic", company.code, company.listing_id, company.start, company.end
    )
    unit.symbols.record(symbol, start=start, end=end)
    if company.isin is not None:
        identifier = InstrumentIdentifier(
            company.instrument_id, IdentifierScheme.ISIN, company.isin, company.start, company.end
        )
        unit.instruments.record_identifier(identifier, start=start, end=end)


def open_markets(
    store: Any,
    clock: Clock,
    companies: Iterable[Company] = COMPANIES,
    calendars: Sequence[CompiledCalendar] | None = None,
    declaration: Any = None,
    mapping: FileMapping = MAPPING,
    rules: Sequence[AvailabilityRule] = (),
) -> None:
    """Fill an empty store: dataset, mapping, calendars and companies."""
    with store.unit_of_work() as unit:
        for rule in rules:
            unit.datasets.add_rule(rule)
        synthetic_datasets.register(unit.datasets, declaration)
        unit.datasets.add_mapping(mapping)
        for compiled in calendars or (calendar("xnse"), calendar("xnys")):
            unit.calendars.publish(compiled)
        for company in companies:
            list_company(unit, clock, company)


type Row = Mapping[str, str]


def row(company: Company, day: date | str, close: str = "101.50", **change: str) -> dict[str, str]:
    """A plausible bar as text."""
    price = Decimal(close)
    made = {
        "code": company.code,
        "session_date": str(day),
        "venue": company.venue,
        "currency": CURRENCY[company.venue].code,
        "open": close,
        "high": str(price + 1),
        "low": str(price - 1),
        "close": close,
        "volume": "1000",
        "turnover": "",
        "vwap": "",
        "isin": company.isin or "",
    }
    return made | change


def csv_file(rows: Iterable[Row], columns: Sequence[str] = (*COLUMNS, "isin")) -> bytes:
    lines = [",".join(columns), *(",".join(r[name] for name in columns) for r in rows)]
    return ("\n".join(lines) + "\n").encode()
