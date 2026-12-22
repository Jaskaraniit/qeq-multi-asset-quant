"""DC-05: raw prices with split-adjusted volume are refused, per field (AC-P2-07)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest
import synthetic_datasets as syn

from qeq.core.errors import DataValidationError, NotFoundError
from qeq.data import datasets as catalog
from qeq.data.model.dataset import BAR_FIELDS, AdjustmentBasis
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

DEFECTS: Mapping[str, dict[str, Any] | None] = {
    "split": {"basis": AdjustmentBasis.SPLIT},
    "split_and_dividend": {"basis": AdjustmentBasis.SPLIT_AND_DIVIDEND},
    "unspecified": {"basis": AdjustmentBasis.UNSPECIFIED},
    "undeclared": None,
    "no_source": {"source": None},
}


def check(field: str, defect: str) -> None:
    """The canary: registration fails, names the field, and creates no dataset."""
    change = DEFECTS[defect]
    declared = tuple(
        syn.field(name, **(change or {} if name == field else {}))
        for name in BAR_FIELDS
        if name != field or change is not None
    )
    store = MemoryStore(build_schema_registry())
    with store.unit_of_work() as unit:
        with pytest.raises(DataValidationError) as caught:
            syn.register(unit.datasets, syn.declaration(declared=declared))
        assert caught.value.details["field"] == field
        assert caught.value.details["reason"] == defect
        with pytest.raises(NotFoundError):
            unit.datasets.declaration("syn-bars")


@pytest.mark.parametrize("field", BAR_FIELDS)
@pytest.mark.parametrize("defect", sorted(DEFECTS))
def test_a_field_that_is_not_proven_raw_is_refused(field: str, defect: str) -> None:
    check(field, defect)


def test_five_raw_fields_with_sources_are_accepted() -> None:
    with MemoryStore(build_schema_registry()).unit_of_work() as unit:
        made = syn.register(unit.datasets)
        assert unit.datasets.declaration("syn-bars") == made


def test_the_canary_catches_a_dataset_wide_label(monkeypatch: pytest.MonkeyPatch) -> None:
    """A wrong variant that trusts the provider's label "unadjusted" must be caught."""

    def trusts_the_label(dataset: Any) -> None:
        if dataset.claim != "unadjusted":
            raise AssertionError("not reached: every synthetic dataset carries the label")

    wrong: Callable[[Any], None] = trusts_the_label
    monkeypatch.setattr(catalog, "check_declaration", wrong)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        check("volume", "split")
