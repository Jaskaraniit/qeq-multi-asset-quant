"""Corporate actions from a file (P2-I11; P2-D04).

Layout ``qeq-actions/1``. ``reference`` is the file's own name for the action; the same
reference in a later file is the same action. ``shares_after`` and ``shares_before`` say what
one holding becomes: a split into two and a bonus of one for one are both 2 and 1.
``changed_on`` is the day on which a change or cancellation was announced.

When a record became public (P2-D04):

* first known terms: the end of the announcement day; without one, the close of the session
  before the ex-date;
* changed terms: the end of the day in ``changed_on``; without one, the receipt;
* in every case not later than the receipt, because then QEQ has seen it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Final, Protocol

from qeq.assets.instrument import Listing
from qeq.core.enums import AvailabilityClass, CorporateActionType
from qeq.core.errors import DomainValidationError, NotFoundError
from qeq.core.ids import CorporateActionId, InstrumentId
from qeq.core.money import Money, builtin_currency
from qeq.core.ports import IdGenerator
from qeq.core.time import SessionDate
from qeq.data.corporate_actions.repository import CorporateActions, same_terms
from qeq.data.ingest.normalise import Resolver
from qeq.data.ingest.records import Counts, FactArrival, FileRecord, Layout, RefusedError
from qeq.data.model.corporate_actions import CashBasis, CorporateAction
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.knowledge import end_of_day, start_of_day
from qeq.data.model.reference import ActionReference

__all__ = ["ACTIONS", "ActionReader"]

ACTIONS: Final = Layout(
    "qeq-actions/1",
    (
        "reference",
        "code",
        "venue",
        "type",
        "ex_date",
        "announcement_date",
        "record_date",
        "pay_date",
        "shares_after",
        "shares_before",
        "cash_amount",
        "cash_currency",
        "cash_basis",
        "withholding_tax_rate",
        "new_code",
        "cancelled",
        "changed_on",
    ),
)
_MORE_SHARES: Final = frozenset(
    {CorporateActionType.SPLIT, CorporateActionType.BONUS, CorporateActionType.STOCK_DIVIDEND}
)


type _Times = tuple[datetime | None, AvailabilityClass, str | None]


def _listing(record: FileRecord, column: str, day: date, resolver: Resolver) -> Listing:
    """The owner of a code on the ex-date, or on the day before: the last day of a listing
    can be the day before the ex-date of its delisting."""
    code = record.text(column)
    listing = resolver.listing(code, day) or resolver.listing(code, day - timedelta(days=1))
    if listing is None:
        raise RefusedError(f"no listing has the code {code!r} at the ex-date", "N01/1")
    return listing


def _times(
    record: FileRecord, action: CorporateAction, venue: str, arrival: FactArrival, changed: bool
) -> _Times:
    calendar = arrival.calendars.get(venue)
    if calendar is None:
        raise RefusedError("the venue has no calendar", "V04/1")
    zone = calendar.version.zone
    announced, changed_on = action.announcement_date, record.find_day("changed_on")
    for name, day in (("announcement_date", announced), ("changed_on", changed_on)):
        if day is not None and start_of_day(day, zone) > arrival.received_at:
            raise RefusedError(f"{name} is after the receipt of the file")
    known: datetime
    if changed_on is not None:
        known, rule = end_of_day(changed_on, zone), "change-day-end/1"
    elif changed:
        known, rule = arrival.received_at, "receipt/1"
    elif announced is not None:
        known, rule = end_of_day(announced, zone), "announcement-day-end/1"
    else:
        try:
            before = calendar.previous_session(SessionDate(action.ex_date))
        except NotFoundError:
            return None, AvailabilityClass.UNKNOWN, None
        known, rule = calendar.session_close(before), "session-before-ex/1"
    if arrival.received_at < known:
        return arrival.received_at, AvailabilityClass.OBSERVED, None
    return known, AvailabilityClass.MODELLED, rule


class ActionUnit(Protocol):
    @property
    def actions(self) -> CorporateActions: ...


@dataclass(frozen=True)
class ActionReader:
    """Reads ``qeq-actions/1`` into a :class:`CorporateActions` repository."""

    ids: IdGenerator
    layout: Layout = ACTIONS
    kind: DatasetKind = DatasetKind.CORPORATE_ACTION

    def examine(
        self, records: Sequence[FileRecord], unit: ActionUnit, arrival: FactArrival
    ) -> tuple[dict[int, CorporateAction], dict[int, RefusedError]]:
        """The action of each record, or why it has none. Stores nothing."""
        actions = unit.actions
        found: dict[int, CorporateAction] = {}
        refused: dict[int, RefusedError] = {}
        names = Counter(r.find_text("reference") for r in records)
        for record in records:
            try:
                if names[record.text("reference")] > 1:
                    raise RefusedError("the file has this reference more than once", "V05/1")
                found[record.record] = self._one(record, actions, arrival)
            except RefusedError as error:
                refused[record.record] = error
            except DomainValidationError as error:  # the terms do not fit the type
                refused[record.record] = RefusedError(error.message)
        return found, refused

    def _one(
        self, record: FileRecord, actions: CorporateActions, arrival: FactArrival
    ) -> CorporateAction:
        ex_date = record.day("ex_date")
        listing = _listing(record, "code", ex_date, arrival.resolver)
        venue = record.text("venue")
        if listing.exchange.mic != venue:
            raise RefusedError(f"the listing belongs to {listing.exchange.mic}", "N01/1")
        kind = record.member("type", CorporateActionType)
        after, before = record.find_integer("shares_after"), record.find_integer("shares_before")
        if kind in _MORE_SHARES and after is not None and before is not None and after <= before:
            raise RefusedError(f"a {kind.value} leaves more shares than before, not {after}")
        new_instrument: InstrumentId | None = None
        if record.find_text("new_code") is not None:
            new_instrument = _listing(record, "new_code", ex_date, arrival.resolver).instrument_id
        stored = actions.find(arrival.dataset_id, record.text("reference"))
        action = CorporateAction(
            ca_id=stored or CorporateActionId.new(self.ids),
            instrument_id=listing.instrument_id,
            type=kind,
            ex_date=ex_date,
            recorded_at=arrival.received_at,  # the repository sets it
            batch_id=arrival.batch_id,
            revision=1,
            announcement_date=record.find_day("announcement_date"),
            record_date=record.find_day("record_date"),
            pay_date=record.find_day("pay_date"),
            ratio_numerator=after,
            ratio_denominator=before,
            cash_amount=_cash(record),
            new_instrument_id=new_instrument,
            withholding_tax_rate=record.find_number("withholding_tax_rate"),
            cancelled=record.flag("cancelled"),
            cash_basis=record.find_member("cash_basis", CashBasis),
        )
        times = _times(record, action, venue, arrival, stored is not None)
        action = replace(
            action, available_at=times[0], availability_class=times[1], availability_rule=times[2]
        )
        if stored is None:
            _no_twin(action, actions, arrival.dataset_id)
        else:
            _in_order(action, actions)
        return action

    def store(
        self,
        found: Sequence[tuple[FileRecord, CorporateAction]],
        unit: ActionUnit,
        arrival: FactArrival,
    ) -> Counts:
        """Store new and changed actions."""
        actions, counts = unit.actions, Counts()
        for record, action in found:
            old = actions.history(action.ca_id)
            if old and same_terms(old[-1], action):
                counts.unchanged += 1
                continue
            actions.put(action)
            if not old:
                reference = record.text("reference")
                actions.refer(ActionReference(arrival.dataset_id, reference, action.ca_id))
                counts.first += 1
            elif action.cancelled:
                counts.withdrawn += 1
            else:
                counts.changed += 1
        return counts


def _cash(record: FileRecord) -> Money | None:
    amount, currency = record.find_number("cash_amount"), record.find_text("cash_currency")
    if (amount is None) != (currency is None):
        raise RefusedError("cash_amount and cash_currency belong together")
    return None if amount is None or currency is None else Money(amount, builtin_currency(currency))


def _in_order(action: CorporateAction, actions: CorporateActions) -> None:
    """A change cannot have been public before the terms that it changes."""
    old = actions.history(action.ca_id)[-1]
    if (
        not same_terms(old, action)
        and old.available_at is not None
        and action.available_at is not None
        and action.available_at < old.available_at
    ):
        raise RefusedError("the change would be public before the terms that it changes")


def _no_twin(action: CorporateAction, actions: CorporateActions, dataset_id: str) -> None:
    """Two datasets may describe one action. Stored twice, it would be applied twice."""
    for other in actions.latest(action.instrument_id):
        if (other.type, other.ex_date, other.cancelled) != (action.type, action.ex_date, False):
            continue
        names = [r for r in actions.references(other.ca_id) if r.dataset_id != dataset_id]
        if names:
            raise RefusedError(
                f"{names[0].dataset_id} already has a {action.type.value} on this ex-date", "V05/1"
            )
