"""Lands one payload in a raw store; run by :mod:`crash` in its own process."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from crash import dies_at

from qeq.data.model.batch import RawPayload
from qeq.infra.store.raw import FileRawStore
from qeq.schema_catalog import build_schema_registry


def payload(content: bytes = b"date,open\n2024-03-01,10.10\n" * 50) -> RawPayload:
    received = datetime(2026, 12, 22, 9, tzinfo=UTC)
    return RawPayload("synthetic", "syn-bars", content, "bars.csv", "file import", received)


if __name__ == "__main__":
    FileRawStore(Path(sys.argv[1]), build_schema_registry(), dies_at(sys.argv[2])).land(payload())
