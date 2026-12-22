"""Raw objects, batches and events check themselves (P2-I06)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

import pytest

from qeq.core.errors import DomainValidationError
from qeq.schema_catalog import instances


@pytest.mark.parametrize(
    ("schema", "change", "reason"),
    [
        ("raw_object", {"sha256": "A" * 64}, "invalid_hash"),
        ("raw_object", {"size": -1}, "invalid_size"),
        ("raw_object", {"size": True}, "invalid_size"),
        ("raw_object", {"original_name": "a/b"}, "invalid_name"),
        ("raw_object", {"origin": "https://example.org/#x"}, "unsafe_origin"),
        ("raw_object", {"received_at": datetime(2026, 1, 1)}, None),  # noqa: DTZ001
        ("ingest_batch", {"inputs": ("b" * 64, "a" * 64)}, "invalid_inputs"),
        ("ingest_batch", {"inputs": ("x",)}, "invalid_hash"),
        ("ingest_batch", {"mapping": "syn"}, "invalid_rule"),
        ("ingest_batch", {"generation": 0}, "invalid_generation"),
        ("ingest_batch", {"generation": 2}, "invalid_batch_id"),
        ("batch_event", {"batch_id": "b-1"}, "invalid_batch_id"),
        ("batch_event", {"sequence": 0}, "invalid_sequence"),
        ("batch_event", {"state": "landed"}, "invalid_state"),
    ],
)
def test_records_check_themselves(schema: str, change: dict[str, Any], reason: str | None) -> None:
    record: Any = instances()[(f"qeq.data.{schema}", 1)][0]
    with pytest.raises(DomainValidationError) as caught:
        replace(record, **change)
    assert reason is None or caught.value.details["reason"] == reason
