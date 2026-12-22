"""The generic file import keeps the provider contract, as CSV and as Parquet (P2-I08)."""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import synthetic_datasets as syn
from provider_suite import DAY, Cells, ProviderSuite

from qeq.data.model.rows import FileFormat, FileMapping, MappedColumn
from qeq.data.providers import FileBarsAdapter
from qeq.schema_catalog import instances

NAMES = ("Ticker", "O", "H", "L", "C", "Qty")
_MAPPING: Any = instances()[("qeq.data.file_mapping", 1)][0]
CSV: FileMapping = replace(
    _MAPPING,
    columns=(
        MappedColumn("Day", "session_date", Decimal(1)),
        *(
            MappedColumn(source, target, Decimal(1))
            for source, target in zip(
                NAMES, ("code", "open", "high", "low", "close", "volume"), strict=True
            )
        ),
    ),
    ignored=("Remark",),
    date_format="%d-%b-%Y",
)


class TestCsv(ProviderSuite):
    def adapter(self) -> FileBarsAdapter:
        return FileBarsAdapter(syn.PROVIDER, CSV)

    def file(self, rows: Sequence[Cells], *, extra: str | None = None) -> bytes:
        header = ["Day", *NAMES, "Remark", *([extra] if extra else [])]
        lines = [header]
        for row in rows:
            quoted = [f'"{cell}"' if "," in cell else cell for cell in row]
            lines.append([f"{DAY:%d-%b-%Y}", *quoted, "x", *(["1"] if extra else [])])
        return "\r\n".join(",".join(line) for line in lines).encode() + b"\r\n"


class TestParquet(ProviderSuite):
    def adapter(self) -> FileBarsAdapter:
        return FileBarsAdapter(syn.PROVIDER, replace(CSV, format=FileFormat.PARQUET))

    def file(self, rows: Sequence[Cells], *, extra: str | None = None) -> bytes:
        columns: dict[str, Any] = {"Day": pa.array([DAY] * len(rows), pa.date32())}
        for index, name in enumerate(NAMES):
            columns[name] = pa.array([row[index] for row in rows])
        if extra:
            columns[extra] = pa.array(["1"] * len(rows))
        sink = io.BytesIO()
        pq.write_table(pa.table(columns), sink)
        return sink.getvalue()
