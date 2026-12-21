"""Negative typing cases for qeq.core.ids (P1-I07, AC-P1-09).

mypy --strict must report exactly the errors marked ``# expect[...]``; see README.md.
"""

from uuid import UUID

from qeq.core.ids import ContentId, ExecutionId, InstrumentId, ListingId, OrderId, RunId


def place(order_id: OrderId) -> None: ...


def quote(listing_id: ListingId) -> None: ...


def misuse(
    instrument: InstrumentId,
    listing: ListingId,
    raw: UUID,
    content: ContentId,
    execution: ExecutionId,
) -> None:
    place(instrument)  # expect[arg-type]
    place(raw)  # expect[arg-type]
    place(content)  # expect[arg-type]
    place(execution)  # expect[arg-type]
    quote(instrument)  # expect[arg-type]
    order: OrderId = listing  # expect[assignment]
    run: RunId = raw  # expect[assignment]
    OrderId("019b76da-a800-705b-ba2f-68b196d243d2")  # expect[arg-type]
    OrderId(instrument)  # expect[arg-type]
    place(OrderId(raw))  # correct: no error expected
    del order, run
