"""Reading files without losing a digit or a record (P2-I08)."""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import synthetic_datasets as syn
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.errors import DomainValidationError, ProviderError
from qeq.data.model.rows import (
    DecodedBatch,
    FileFormat,
    FileMapping,
    MappedColumn,
    RowProblem,
)
from qeq.data.providers import FileBarsAdapter, tables
from qeq.data.providers.tables import read_csv, unzip
from qeq.schema_catalog import instances

MAPPING: FileMapping = instances()[("qeq.data.file_mapping", 1)][0]  # type: ignore[assignment]
HEADER = "code,session_date,open,high,low,close,volume,note"
ROW = "SYN,2024-07-09,1.10,2,1,2,5,x"


def decode(text: str | bytes, **change: Any) -> DecodedBatch:
    content = text if isinstance(text, bytes) else text.encode()
    return FileBarsAdapter(syn.PROVIDER, replace(MAPPING, **change)).decode(content)


def refused(content: bytes | str, **change: Any) -> object:
    with pytest.raises(ProviderError) as caught:
        decode(content, **change)
    return caught.value.details["reason"]


@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"])
@pytest.mark.parametrize("mark", [b"", b"\xef\xbb\xbf"])
def test_line_ends_byte_order_mark_and_blank_lines(end: str, mark: bytes) -> None:
    batch = decode(mark + end.join([HEADER, ROW, "", ROW, ""]).encode())
    assert batch.records == len(batch.rows) == 2
    assert batch.rows[0].values["open"] == Decimal("1.10")


def test_quotes_spaces_and_empty_cells() -> None:
    batch = decode(f'{HEADER}\n" SYN ",2024-07-09, 1.10 ,2,1,2,5,"a, ""b""\nc"\n')
    (row,) = batch.rows
    assert (row.code, row.values["open"]) == ("SYN", Decimal("1.10"))
    empty = decode(f"{HEADER}\nSYN,2024-07-09,,2,1,2,5,\n").rows[0]
    assert empty.values["open"] is None  # missing stays missing; validation rejects it
    assert empty.values["turnover"] is None


@pytest.mark.parametrize(
    ("row", "why"),
    [
        ("SYN,2024-07-09,1,2,1,2,5", "7 cells instead of 8"),
        ("SYN,2024-07-09,1,2,1,2,5,x,y", "9 cells instead of 8"),
        (",2024-07-09,1,2,1,2,5,x", "code: empty"),
        ("SYN,09-07-2024,1,2,1,2,5,x", "does not have the form"),
        ("SYN,2024-02-30,1,2,1,2,5,x", "does not have the form"),
        ("SYN,2024-07-09,1 000,2,1,2,5,x", "not a plain decimal number"),
    ],
)
def test_a_record_that_cannot_be_read_is_reported(row: str, why: str) -> None:
    batch = decode(f"{HEADER}\n{ROW}\n{row}\n")
    assert len(batch.rows) == 1
    (problem,) = batch.problems
    assert (problem.record, why in problem.reason) == (2, True)
    assert "2024" in problem.raw


def test_units_are_applied_exactly() -> None:
    columns = tuple(
        replace(c, factor=Decimal("0.01") if c.target == "open" else c.factor)
        for c in MAPPING.columns
    )
    (row,) = decode(f"{HEADER}\nSYN,2024-07-09,10110,2,1,2,5,x\n", columns=columns).rows
    assert row.values["open"] == Decimal("101.10")


def test_venue_currency_and_isin_can_be_columns() -> None:
    columns = (
        *MAPPING.columns,
        *(MappedColumn(n, n, Decimal(1)) for n in ("venue", "currency", "isin")),
    )
    text = f"{HEADER},venue,currency,isin\n{ROW},XNYS,USD, \n{ROW},XNYS,USD,INE000000001\n"
    one, two = decode(text, columns=columns, venue=None, currency=None).rows
    assert (one.venue, one.currency, one.isin, two.isin) == ("XNYS", "USD", None, "INE000000001")


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"", "empty"),
        (b"\n\n", "empty"),
        (f"{HEADER}\n{ROW}\n".encode() + b"\xff", "encoding"),
        (f"{HEADER}\nA\x00B".encode(), "nul"),
        (f'{HEADER}\n"open quote'.encode(), "csv"),
        (f"{HEADER},note\n".encode(), "duplicate_column"),
        (b"code,session_date\n", "columns"),
        (f"{HEADER},\n".encode(), "columns"),  # a nameless last column must be declared
        (HEADER.encode() + b"\n" + b"x" * (tables.MAX_FIELD + 1), "csv"),
    ],
)
def test_a_file_that_is_not_as_declared_is_refused(content: bytes, reason: str) -> None:
    assert refused(content) == reason


def test_a_nameless_column_can_be_declared() -> None:
    assert len(decode(f"{HEADER},\n{ROW},\n", ignored=("note", "")).rows) == 1


def zipped(*members: tuple[str, bytes]) -> bytes:
    sink = io.BytesIO()
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in members:
            archive.writestr(name, content)
    return sink.getvalue()


def test_an_archive_with_one_file_is_read_whatever_its_name() -> None:
    text = f"{HEADER}\n{ROW}\n"
    # The name inside the archive is never used, so a path in it does no harm.
    assert decode(zipped(("../../etc/x.csv", text.encode()))) == decode(text)


def test_dangerous_archives_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    one = ("a.csv", b"x")
    assert refused(zipped(one, ("b.csv", b"y"))) == "zip_members"
    assert refused(zipped()) != "columns"
    assert refused(zipped(("folder/", b""))) == "zip_members"
    assert refused(zipped(("bomb.csv", b"0" * 5_000_000))) == "zip_size"
    assert refused(zipped(("inner.zip", zipped(one)))) == "zip_nested"
    good = zipped(one)
    assert refused(good[: len(good) // 2]) == "zip_broken"
    monkeypatch.setattr(tables, "MAX_UNPACKED", 0)
    assert refused(good) == "zip_size"
    assert unzip(b"plain") == b"plain"


def parquet(**columns: Any) -> bytes:
    base = {
        "code": pa.array(["SYN"]),
        "session_date": pa.array([date(2024, 7, 9)], pa.date32()),
        "open": pa.array([Decimal("1.10")], pa.decimal128(20, 2)),
        "high": pa.array([2], pa.int64()),
        "low": pa.array(["1"]),
        "close": pa.array(["2"], pa.large_string()),
        "volume": pa.array([5], pa.int32()),
        "note": pa.nulls(1),
    }
    sink = io.BytesIO()
    pq.write_table(pa.table(base | columns), sink)
    return sink.getvalue()


def test_parquet_columns_are_read_exactly() -> None:
    (row,) = decode(parquet(), format=FileFormat.PARQUET).rows
    assert row.values["open"] == Decimal("1.10")
    assert row.session_date == date(2024, 7, 9)
    small = parquet(open=pa.array([Decimal("0.0000000001")], pa.decimal128(20, 10)))
    assert decode(small, format=FileFormat.PARQUET).rows[0].values["open"] == Decimal("1E-10")


@pytest.mark.parametrize(
    "column", [pa.array([1.1]), pa.array([1.1], pa.float32()), pa.array([True]), pa.array([[1]])]
)
def test_parquet_floats_are_refused(column: Any) -> None:
    assert refused(parquet(open=column), format=FileFormat.PARQUET) == "column_type"
    assert refused(b"PAR1 nothing", format=FileFormat.PARQUET) == "parquet"


cells = st.text(st.characters(codec="utf-8", exclude_characters="\x00"), max_size=8)


@given(st.lists(st.lists(cells, min_size=1, max_size=10), max_size=12))
def test_no_record_is_ever_lost(records: list[list[str]]) -> None:
    """Rows in = rows out + rows reported, for any content."""
    sink = io.StringIO(newline="")
    writer = csv.writer(sink)
    writer.writerow(HEADER.split(","))
    writer.writerows(records)
    batch = decode(sink.getvalue())
    seen = read_csv(sink.getvalue().encode(), encoding="utf-8", delimiter=",")
    assert batch.records == len(records) == len(seen.cells)
    assert len(batch.rows) + len(batch.problems) == len(records)


def test_a_lost_record_is_an_error() -> None:
    problem = RowProblem(1, "x", "y")
    for records, problems in ((2, (problem,)), (1, ()), (2, (problem, problem))):
        with pytest.raises(DomainValidationError, match="once"):
            DecodedBatch(records, (), problems)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"mapping_id": "syn"}, "invalid_rule"),
        ({"format": "csv"}, "invalid_format"),
        ({"columns": MAPPING.columns[1:]}, "missing_target"),
        ({"ignored": ("code",)}, "not_unique"),
        ({"venue": None}, "venue_currency"),
        ({"venue": "nse"}, "invalid_mic"),
        ({"date_format": "%Y-%m-%dT%H"}, "invalid_date_format"),
        ({"encoding": "utf-16"}, "invalid_encoding"),
        ({"delimiter": '"'}, "invalid_delimiter"),
        ({"delimiter": ";;"}, "invalid_delimiter"),
    ],
)
def test_mappings_check_themselves(change: dict[str, Any], reason: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        replace(MAPPING, **change)
    assert caught.value.details["reason"] == reason


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        (("", "open", Decimal(1)), "invalid_source"),
        (("x", "adjusted_close", Decimal(1)), "invalid_target"),
        (("x", "open", Decimal(0)), "invalid_factor"),
        (("x", "open", 1.0), "invalid_factor"),
        (("x", "code", Decimal(2)), "invalid_factor"),
    ],
)
def test_mapped_columns_check_themselves(arguments: Any, reason: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        MappedColumn(*arguments)
    assert caught.value.details["reason"] == reason
