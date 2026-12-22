"""Stored corporate actions with their history (P2-I11; P2-D04, DATA §4.8).

Nothing is applied here. A changed or cancelled action is a new revision, and the terms
before it stay visible at earlier knowledge times.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields, replace
from datetime import datetime
from typing import Final

from qeq.core.errors import NotFoundError
from qeq.core.ids import CorporateActionId, InstrumentId
from qeq.core.ports import Clock
from qeq.data.facts import FactKind, FactStore, by_key
from qeq.data.model.corporate_actions import CORPORATE_ACTION_SCHEMA, CorporateAction
from qeq.data.model.knowledge import FactTimes
from qeq.data.model.reference import ACTION_REFERENCE_SCHEMA, ActionReference
from qeq.data.pit.selection import Revision, known_at

__all__ = ["CORPORATE_ACTION_KINDS", "CorporateActions", "same_terms"]

CORPORATE_ACTION: Final = FactKind[CorporateAction](
    table="corporate_action",
    schema=CORPORATE_ACTION_SCHEMA,
    version=2,
    record_type=CorporateAction,
    columns=lambda r: {
        "ca_id": r.ca_id.value,
        "instrument_id": r.instrument_id.value,
        "type": r.type.value,
        "ex_date": r.ex_date,
        "cancelled": r.cancelled,
    },
    key=("ca_id",),
)
ACTION_REFERENCE: Final = FactKind[ActionReference](
    table="action_reference",
    schema=ACTION_REFERENCE_SCHEMA,
    version=1,
    record_type=ActionReference,
    columns=lambda r: {
        "dataset_id": r.dataset_id,
        "reference": r.reference,
        "ca_id": r.ca_id.value,
    },
    key=("dataset_id", "reference"),
)
CORPORATE_ACTION_KINDS: Final = (CORPORATE_ACTION, ACTION_REFERENCE)

#: How the record came here, not what the action is.
_NOT_TERMS: Final = frozenset(
    {
        "ca_id",
        "recorded_at",
        "batch_id",
        "revision",
        "available_at",
        "availability_class",
        "availability_rule",
    }
)
_TERMS: Final = tuple(f.name for f in fields(CorporateAction) if f.name not in _NOT_TERMS)


def same_terms(one: CorporateAction, other: CorporateAction) -> bool:
    return all(getattr(one, name) == getattr(other, name) for name in _TERMS)


class CorporateActions:
    """Implements :class:`~qeq.data.ports.CorporateActionRepository`."""

    def __init__(self, store: FactStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    def put(self, action: CorporateAction) -> int:
        """Store the next revision of an action and return its number. ``revision`` and
        ``recorded_at`` are set here, whatever ``action`` says."""
        CORPORATE_ACTION.check_type(action)
        number = len(self.history(action.ca_id)) + 1
        stored = replace(action, revision=number, recorded_at=self._clock.now())
        times = FactTimes(
            stored.ex_date,
            stored.available_at,
            stored.availability_class,
            stored.availability_rule,
            stored.recorded_at,
        )
        return self._store.append(CORPORATE_ACTION, stored, times)

    def history(self, ca_id: CorporateActionId) -> tuple[CorporateAction, ...]:
        """Every revision of one action, oldest first; empty if the ID is unknown."""
        return tuple(r.record for r in self._store.history(CORPORATE_ACTION, ca_id=ca_id.value))

    def get_revision(self, ca_id: CorporateActionId, revision: int) -> CorporateAction:
        for action in self.history(ca_id):
            if action.revision == revision:
                return action
        raise NotFoundError(
            f"no revision {revision} of corporate action {ca_id}",
            details={"ca_id": str(ca_id), "revision": revision},
        )

    def for_instrument(
        self, instrument_id: InstrumentId, as_of: datetime
    ) -> tuple[CorporateAction, ...]:
        """The actions that were publicly known at ``as_of``, by ex-date. An action counts
        with the terms known then, and not at all once its cancellation was known."""
        # A change could name another instrument, so the whole history of each action counts.
        known = [
            known_at(revisions, as_of)
            for revisions in by_key(
                CORPORATE_ACTION,
                self._histories(
                    r.record.ca_id
                    for r in self._store.history(
                        CORPORATE_ACTION, instrument_id=instrument_id.value
                    )
                ),
            ).values()
        ]
        found = [r.record for r in known if r is not None]
        return tuple(
            sorted(
                (a for a in found if a.instrument_id == instrument_id and not a.cancelled),
                key=lambda a: (a.ex_date, a.type.value, str(a.ca_id)),
            )
        )

    def _histories(self, ca_ids: Iterable[CorporateActionId]) -> list[Revision[CorporateAction]]:
        return [
            revision
            for ca_id in sorted(set(ca_ids))
            for revision in self._store.history(CORPORATE_ACTION, ca_id=ca_id.value)
        ]

    def latest(self, instrument_id: InstrumentId) -> tuple[CorporateAction, ...]:
        """The newest revision of every action of an instrument, cancelled ones included."""
        found = {
            r.record.ca_id
            for r in self._store.history(CORPORATE_ACTION, instrument_id=instrument_id.value)
        }
        newest = [self.history(ca_id)[-1] for ca_id in sorted(found)]
        return tuple(a for a in newest if a.instrument_id == instrument_id)

    def find(self, dataset_id: str, reference: str) -> CorporateActionId | None:
        """The action that a dataset calls ``reference``."""
        found = self._store.history(ACTION_REFERENCE, dataset_id=dataset_id, reference=reference)
        return found[0].record.ca_id if found else None

    def refer(self, reference: ActionReference) -> None:
        """Remember what a dataset calls an action. Written once."""
        self._store.append(ACTION_REFERENCE, reference)

    def references(self, ca_id: CorporateActionId) -> tuple[ActionReference, ...]:
        return tuple(r.record for r in self._store.history(ACTION_REFERENCE, ca_id=ca_id.value))
