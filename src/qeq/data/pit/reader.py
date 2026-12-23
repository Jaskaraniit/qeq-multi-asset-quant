"""Reading a dataset as it was known at K (P2-I12; ADR-0005, P2-D04, P2-D06, P2-D19).

:class:`DatasetReader` is the only way from stored bars to research code. The **decision
view** answers with what was public at the knowledge time of the question. There is no
default time and no "latest". The **execution view** serves fill models: a field can be read
once it existed at the venue (BT §4.1), and never before.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pyarrow as pa

from qeq.assets.instrument import InstrumentIdentifier, Listing
from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataValidationError, LookAheadError, NotFoundError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.time import SessionDate, utc_instant
from qeq.data.calendars import VersionedCalendar
from qeq.data.corporate_actions.adjust import AdjustedPanel, AdjustmentMethod, adjust
from qeq.data.ingest.availability import MINIMUM_LAG, available_at
from qeq.data.model.bar_table import PRICES, VALUES, BarTable, RowStatus
from qeq.data.model.corporate_actions import CorporateAction
from qeq.data.model.curated import CuratedFile
from qeq.data.pit.bars import column, visible_rows
from qeq.data.pit.panel import BarPanel, Cell, SessionRange
from qeq.data.pit.selection import known_at, within
from qeq.data.ports import CuratedStore
from qeq.data.repositories import Repositories

__all__ = ["DatasetReader", "ExecutionView"]

#: The fields that a panel has unless the caller asks for others.
FIELDS: Final = (*PRICES, "volume")
#: Later than every stored time: the newest vintage of everything.
_NOW: Final = datetime(9999, 1, 1, tzinfo=UTC)
_EPOCH: Final = date(1970, 1, 1).toordinal()


class DatasetReader:
    """Implements :class:`~qeq.data.ports.PitReader` for one dataset."""

    def __init__(
        self,
        facts: Repositories,
        store: CuratedStore,
        dataset_id: str,
        files: Sequence[CuratedFile] | None = None,
        snapshot_id: str | None = None,
        until: datetime | None = None,
    ) -> None:
        """``files`` are the curated files that count; by default all that are registered.
        ``until`` is the latest knowledge time that may be asked about."""
        self._facts = facts
        self._store = store
        self._dataset = facts.datasets.declaration(dataset_id)
        self._rule = facts.datasets.rule(self._dataset.availability_rule)
        self._files = facts.curated.of_dataset(dataset_id) if files is None else tuple(files)
        self._batches = {b.batch_id for b in facts.batches.of_dataset(dataset_id)}
        self._calendars: dict[tuple[str, datetime], VersionedCalendar] = {}
        self.dataset_id = dataset_id
        self.snapshot_id = snapshot_id
        self._until = until
        #: Bars that decision views returned, by availability class (DATA §5.2.4).
        self.reads: Counter[AvailabilityClass] = Counter()

    # -- the decision view
    def bars(
        self,
        listings: Sequence[ListingId],
        sessions: SessionRange,
        *,
        as_of: datetime,
        fields: Sequence[str] = FIELDS,
    ) -> BarPanel:
        """The bars of ``listings`` as known at ``as_of``. The days are those on which a
        venue of these listings had a session, as far as was known then."""
        panel = self._panel(tuple(listings), sessions, self._at(as_of), tuple(fields))
        self.reads.update(panel.profile)
        return panel

    def listing(self, listing_id: ListingId, *, as_of: datetime) -> Listing | None:
        """The listing as known then: an end that was not announced is not there."""
        return self._facts.listings.as_of(listing_id, self._at(as_of))

    def identifiers(
        self, instrument_id: InstrumentId, *, as_of: datetime
    ) -> tuple[InstrumentIdentifier, ...]:
        return self._facts.instruments.identifiers_as_of(instrument_id, self._at(as_of))

    def corporate_actions(
        self, instrument_id: InstrumentId, *, as_of: datetime
    ) -> tuple[CorporateAction, ...]:
        return self._facts.actions.for_instrument(instrument_id, self._at(as_of))

    def calendar(self, mic: str, *, as_of: datetime) -> VersionedCalendar:
        return self._calendar(mic, self._at(as_of))

    def _at(self, as_of: datetime) -> datetime:
        return within(as_of, self._until)

    def _calendar(self, mic: str, as_of: datetime) -> VersionedCalendar:
        key = (mic, as_of)
        if key not in self._calendars:
            self._calendars[key] = self._facts.calendars.calendar_as_of(mic.lower(), as_of)
        return self._calendars[key]

    def adjusted(self, panel: BarPanel, *, method: AdjustmentMethod) -> AdjustedPanel:
        """``panel`` adjusted by a named method, with the corporate actions known at the
        panel's own ``as_of``. The panel must come from this dataset and snapshot."""
        given: object = panel
        actions = {}
        if isinstance(given, BarPanel):  # anything else is refused below
            if (given.dataset_id, given.snapshot_id) != (self.dataset_id, self.snapshot_id):
                raise DataValidationError(
                    "the panel was read from other data", details={"reason": "other_data"}
                )
            for listing_id, history in self._facts.listings.histories(given.listings).items():
                instrument = history[-1].record.instrument_id
                actions[listing_id] = self._facts.actions.for_instrument(instrument, given.as_of)
        return adjust(panel, actions, method=method)

    def expected(self, mic: str, day: date, *, as_of: datetime) -> Cell:
        """What an empty cell of ``mic`` on ``day`` means at ``as_of``: no session, not
        public yet, or public (``NO_OBSERVATION``)."""
        calendar = self.calendar(mic, as_of=as_of)
        if not calendar.is_session(SessionDate(day)):
            return Cell.NOT_A_SESSION
        return self._expected(calendar, day, utc_instant(as_of))

    def with_bars(
        self, venues: Collection[str], sessions: SessionRange, *, as_of: datetime
    ) -> tuple[ListingId, ...]:
        """The listings of ``venues`` that have a visible row in the range, ended ones
        included."""
        table, chosen = self._rows(set(venues), None, sessions, self._at(as_of))
        names = column(table, "listing_id").take(pa.array(chosen, pa.int64())).unique()
        return tuple(sorted(ListingId.from_str(name) for name in names.to_pylist()))

    # -- the execution view
    def execution(self, listings: Sequence[ListingId], sessions: SessionRange) -> ExecutionView:
        """What fill models may read, each field from the moment it existed."""
        # The newest listings and calendars that are stored, which no decision may see.
        ids = tuple(listings)
        venues = {
            i: history[-1].record.exchange.mic
            for i, history in self._facts.listings.histories(ids).items()
        }
        calendars = {mic: self._calendar(mic, _NOW) for mic in sorted(set(venues.values()))}
        panel = self._panel(ids, sessions, _NOW, VALUES)
        return ExecutionView(panel, venues, calendars, self._until)

    # -- both
    def _panel(
        self,
        listings: tuple[ListingId, ...],
        sessions: SessionRange,
        as_of: datetime,
        fields: tuple[str, ...],
    ) -> BarPanel:
        if len(set(listings)) != len(listings):
            raise ValueError("each listing once")
        histories = self._facts.listings.histories(listings)
        # The venue of a listing never changes, so its latest record may say it.
        venues = {i: history[-1].record.exchange.mic for i, history in histories.items()}
        calendars = {mic: self._calendar(mic, as_of) for mic in sorted(set(venues.values()))}
        span = (SessionDate(sessions.first), SessionDate(sessions.last))
        open_days = {mic: {s.value for s in c.sessions(*span)} for mic, c in calendars.items()}
        days = tuple(sorted(set().union(*open_days.values())))
        expected = {
            mic: np.array(
                [
                    self._expected(calendar, day, as_of)
                    if day in open_days[mic]
                    else Cell.NOT_A_SESSION
                    for day in days
                ],
                np.int8,
            )
            for mic, calendar in calendars.items()
        }
        status = np.empty((len(listings), len(days)), np.int8)
        axis = np.array([day.toordinal() for day in days], np.int64)
        for row, listing_id in enumerate(listings):
            found = known_at(histories[listing_id], as_of)
            alive = np.zeros(len(days), np.bool_)
            if found is not None:
                first, end = found.record.valid_from, found.record.valid_to
                alive = axis >= first.toordinal()
                if end is not None:
                    alive &= axis < end.toordinal()
            codes = expected[venues[listing_id]]
            status[row] = np.where(alive | (codes == Cell.NOT_A_SESSION), codes, Cell.NOT_LISTED)
        table, chosen = self._rows(set(venues.values()), listings, sessions, as_of)
        panel = _filled(table, chosen, listings, days, status, fields)
        for row in np.flatnonzero((status == Cell.NO_OBSERVATION).any(axis=1)).tolist():
            refused = self._facts.quality.rejected_days(listings[row], self._batches)
            for position, day in enumerate(days):
                if day in refused and status[row, position] == Cell.NO_OBSERVATION:
                    status[row, position] = Cell.REJECTED
        currencies, availability, words, present = panel
        return BarPanel(
            self.dataset_id,
            self.snapshot_id,
            as_of,
            listings,
            days,
            currencies,
            status,
            availability,
            words,
            present,
        )

    def _expected(self, calendar: VersionedCalendar, day: date, as_of: datetime) -> Cell:
        """What an empty cell means. Only the calendar and the dataset's rule decide, so
        that it never tells whether a value exists that is not visible yet."""
        session = SessionDate(day)
        if as_of < calendar.session_close(session) + MINIMUM_LAG:
            return Cell.NOT_YET_AVAILABLE
        try:
            public = available_at(self._rule, session, calendar)
        except NotFoundError as error:
            # The next session is not known yet, so it has not opened yet either ...
            if error.details.get("reason") == "unknown":
                return Cell.NOT_YET_AVAILABLE
            return Cell.UNKNOWN_AVAILABILITY  # ... or the calendar ends.
        return Cell.NOT_YET_AVAILABLE if as_of < public else Cell.NO_OBSERVATION

    def _rows(
        self,
        venues: set[str],
        listings: tuple[ListingId, ...] | None,
        sessions: SessionRange,
        as_of: datetime,
    ) -> tuple[BarTable, Any]:
        """The files' rows, and the numbers of those that count at ``as_of``."""
        files = [
            f
            for f in self._files
            if f.partition.venue in venues
            and f.first_session <= sessions.last
            and sessions.first <= f.last_session
        ]
        table = self._store.read(files)
        if not len(table):
            return table, np.zeros(0, np.int64)
        day = _numpy(column(table, "session_date").cast(pa.int32()))
        wanted = (day >= _ordinal(sessions.first)) & (day <= _ordinal(sessions.last))
        if listings is not None:
            names = column(table, "listing_id").dictionary_encode()
            asked = {str(i) for i in listings}
            known = [name in asked for name in names.dictionary.to_pylist()]
            if not all(known):
                wanted &= np.array(known, np.bool_)[_numpy(names.indices)]
        return table, visible_rows(table, as_of, wanted)


def _ordinal(day: date) -> int:
    """Days since 1970, as Arrow counts them."""
    return day.toordinal() - _EPOCH


type _Filled = tuple[
    tuple[str | None, ...],
    npt.NDArray[np.int8],
    dict[str, npt.NDArray[np.int64]],
    dict[str, npt.NDArray[np.bool_]],
]


def _filled(
    table: BarTable,
    chosen: Any,
    listings: tuple[ListingId, ...],
    days: tuple[date, ...],
    status: npt.NDArray[np.int8],
    fields: tuple[str, ...],
) -> _Filled:
    """Put the ``chosen`` rows into their cells. ``status`` is updated in place."""
    shape = (len(listings), len(days))
    availability = np.full(shape, -1, np.int8)
    words = {name: np.zeros((*shape, 2), np.int64) for name in fields}
    present = {name: np.zeros(shape, np.bool_) for name in fields}
    currencies: list[str | None] = [None] * len(listings)
    if not len(chosen) or not days:
        return tuple(currencies), availability, words, present
    names = column(table, "listing_id").dictionary_encode()
    where = {str(listing_id): row for row, listing_id in enumerate(listings)}
    to_row = np.array([where.get(name, -1) for name in names.dictionary.to_pylist()])
    rows = to_row[_numpy(names.indices)[chosen]]
    axis = np.array([_ordinal(day) for day in days])
    stored = _numpy(column(table, "session_date").cast(pa.int32()))[chosen]
    columns = np.minimum(np.searchsorted(axis, stored), len(days) - 1)
    # A cell without a session or a listing stays empty whatever is stored for it.
    now = status[rows, columns]
    counts = (axis[columns] == stored) & (now != Cell.NOT_A_SESSION) & (now != Cell.NOT_LISTED)
    active = _numpy(column(table, "status"))[chosen] == RowStatus.ACTIVE
    status[rows[counts & ~active], columns[counts & ~active]] = Cell.WITHDRAWN
    taken = counts & active
    # One number for each cell: much faster than a row and a column for each value.
    source, cells = chosen[taken], (rows * len(days) + columns)[taken]
    status.reshape(-1)[cells] = Cell.PRESENT
    availability.reshape(-1)[cells] = _numpy(column(table, "availability_class"))[source]
    for name in fields:
        held = column(table, name)
        raw = np.frombuffer(held.buffers()[1], np.int64, 2 * len(held), 16 * held.offset)
        words[name].reshape(-1, 2)[cells] = raw.reshape(-1, 2).take(source, axis=0)
        present[name].reshape(-1)[cells] = True
        if held.null_count:
            present[name].reshape(-1)[cells] = _numpy(held.is_valid())[source]
            words[name][~present[name]] = 0
    codes = column(table, "currency")
    starts = np.flatnonzero(np.append(True, rows[1:] != rows[:-1]))  # ordered by listing
    for index in starts.tolist():
        currencies[rows[index]] = codes[int(chosen[index])].as_py()
    return tuple(currencies), availability, words, present


def _numpy(held: Any) -> Any:
    return held.to_numpy(zero_copy_only=False)


class ExecutionView:
    """Prices for fill models. A read before the field existed raises ``LookAheadError``."""

    def __init__(
        self,
        panel: BarPanel,
        venues: Mapping[ListingId, str],
        calendars: Mapping[str, VersionedCalendar],
        until: datetime | None = None,
    ) -> None:
        self._panel, self._venues, self._calendars = panel, venues, calendars
        self._until = until
        self._rows = {listing_id: row for row, listing_id in enumerate(panel.listings)}
        self._days = {day: position for position, day in enumerate(panel.days)}

    def field(self, listing_id: ListingId, day: date, name: str, *, at: datetime) -> Decimal | Cell:
        """The exact value of ``name`` in the session of ``day``, or why there is none."""
        at = within(at, self._until)
        if listing_id not in self._rows:
            raise NotFoundError("the listing is not part of this view", details={"reason": "range"})
        if day not in self._days:
            return Cell.NOT_A_SESSION
        row, position = self._rows[listing_id], self._days[day]
        calendar = self._calendars[self._venues[listing_id]]
        if not calendar.is_session(SessionDate(day)):
            return Cell.NOT_A_SESSION
        session = SessionDate(day)
        exists = (
            calendar.session_open(session) if name == "open" else calendar.session_close(session)
        )
        if at < exists:
            raise LookAheadError(
                f"{name} of {day.isoformat()} did not exist yet",
                details={"field": name, "day": day.isoformat(), "exists_at": exists.isoformat()},
            )
        if not self._panel.has(name)[row, position]:
            why = Cell(int(self._panel.status[row, position]))
            return Cell.NO_OBSERVATION if why is Cell.PRESENT else why  # a bar without vwap
        return self._panel.exact(name, row, position)
