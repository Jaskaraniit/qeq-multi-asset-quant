"""What every provider adapter must do (P2-I08; TESTING §7). Reused by each adapter's tests.

A test module makes a subclass of :class:`ProviderSuite` and says how to write a file of its
provider. Files are synthetic, with invented symbols.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import pytest

from qeq.core.errors import ProviderError
from qeq.data.providers import FetchRequest, ProviderAdapter

#: Code, open, high, low, close and volume as text.
Cells = tuple[str, str, str, str, str, str]
DAY = date(2024, 7, 9)
GOOD: Sequence[Cells] = (
    ("SYNALPHA", "101.10", "103.05", "100.95", "102.35", "15200"),
    ("SYNBETA", "7.05", "7.05", "6.9", "6.95", "880"),
)


class ProviderSuite(ABC):
    @abstractmethod
    def adapter(self) -> ProviderAdapter: ...

    @abstractmethod
    def file(self, rows: Sequence[Cells], *, extra: str | None = None) -> bytes:
        """A file with these rows for :data:`DAY`; ``extra`` adds an unknown column."""

    def test_it_is_a_provider_adapter(self) -> None:
        adapter = self.adapter()
        assert isinstance(adapter, ProviderAdapter)
        assert adapter.capabilities().provider
        assert adapter.mapping_id.count("/") == 1
        adapter.plan(FetchRequest("any", DAY, DAY))

    def test_values_are_exact(self) -> None:
        batch = self.adapter().decode(self.file(GOOD))
        assert (batch.records, batch.problems) == (2, ())
        first, second = batch.rows
        assert (first.code, first.session_date, first.currency) == ("SYNALPHA", DAY, "INR")
        assert first.values["open"] == Decimal("101.10")
        assert first.values["high"] == Decimal("103.05")
        assert first.values["low"] == Decimal("100.95")
        assert first.values["close"] == Decimal("102.35")
        assert first.values["volume"] == Decimal(15200)
        assert second.values["low"] == Decimal("6.9")
        assert "SYNALPHA" in first.raw

    def test_decoding_twice_gives_the_same(self) -> None:
        content = self.file(GOOD)
        assert self.adapter().decode(content) == self.adapter().decode(content)

    @pytest.mark.parametrize("number", ["abc", "1,000.5", "1e5", "NaN", "0x10", "1.2.3", "∞"])
    def test_an_unreadable_number_is_a_problem_of_its_row(self, number: str) -> None:
        bad = ("SYNGAMMA", number, "2", "1", "2", "10")
        batch = self.adapter().decode(self.file([*GOOD, bad]))
        assert len(batch.rows) == 2
        (problem,) = batch.problems
        assert problem.record == 3
        assert "SYNGAMMA" in problem.raw

    def test_an_unknown_column_stops_the_file(self) -> None:
        with pytest.raises(ProviderError) as caught:
            self.adapter().decode(self.file(GOOD, extra="ADJ_FACTOR"))
        assert "ADJ_FACTOR" in caught.value.message

    @pytest.mark.parametrize("content", [b"", b"\x00\x01", b"PK\x03\x04broken", b"a,b\n1,2\n"])
    def test_another_file_is_refused_as_a_whole(self, content: bytes) -> None:
        with pytest.raises(ProviderError):
            self.adapter().decode(content)
