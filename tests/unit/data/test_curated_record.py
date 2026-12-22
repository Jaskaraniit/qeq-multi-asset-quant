"""The record of a curated file checks itself (P2-I07)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from qeq.core.errors import DomainValidationError
from qeq.data.model.curated import Partition
from qeq.schema_catalog import instances


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"partition": "syn-bars"}, "invalid_partition"),
        ({"rows": 0}, "invalid_number"),
        ({"size": True}, "invalid_number"),
        ({"schema_version": "1"}, "invalid_number"),
        ({"first_session": date(2024, 3, 5)}, "invalid_range"),
        ({"last_session": date(2025, 1, 1)}, "invalid_range"),
        ({"sha256": ""}, "invalid_hash"),
        ({"logical_hash": "x"}, "invalid_hash"),
    ],
)
def test_records_check_themselves(change: dict[str, Any], reason: str) -> None:
    record: Any = instances()[("qeq.data.curated_file", 1)][0]
    with pytest.raises(DomainValidationError) as caught:
        replace(record, **change)
    assert caught.value.details["reason"] == reason


@pytest.mark.parametrize("arguments", [("A B", "XNSE", 2024), ("a", "nse", 2024), ("a", "XNSE", 0)])
def test_partitions_check_themselves(arguments: tuple[str, str, int]) -> None:
    with pytest.raises(DomainValidationError):
        Partition(*arguments)
