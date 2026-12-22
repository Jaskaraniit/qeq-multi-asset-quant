"""The NSE decoder: contract suite, both formats, and the block by gate NG-1 (P2-I08)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

import pytest
import synthetic_datasets as syn
from provider_suite import DAY, GOOD, Cells, ProviderSuite

from qeq.core.errors import DataValidationError, ProviderError
from qeq.data.model.dataset import check_declaration, gaps
from qeq.data.model.rows import FileMapping
from qeq.data.providers.nse_eod import LEGACY, UDIFF, NseEodAdapter, declared_fields

OLD = (
    "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,"
    "TOTALTRADES,ISIN,"
)
NEW = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,"
    "FininstrmActlXpryDt,StrkPric,OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,"
    "PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,"
    "TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4"
)


def quote(cell: str) -> str:
    return f'"{cell}"' if "," in cell else cell


class NseSuite(ProviderSuite):
    mapping: FileMapping

    def adapter(self) -> NseEodAdapter:
        return NseEodAdapter(self.mapping)

    def test_values_are_exact(self) -> None:
        batch = self.adapter().decode(self.file(GOOD))
        first = batch.rows[0]
        assert (first.code, first.venue, first.session_date) == ("SYNALPHA/EQ", "XNSE", DAY)
        assert first.values["close"] == Decimal("102.35")
        assert first.values["turnover"] == Decimal("1555720.00")
        assert first.isin == "INE000000001"

    def test_a_row_without_a_series_is_a_problem(self) -> None:
        content = self.file(GOOD).replace(b"EQ", b"", 1)
        (problem,) = self.adapter().decode(content).problems
        assert "code: empty" in problem.reason


class TestLegacy(NseSuite):
    mapping = LEGACY

    def file(self, rows: Sequence[Cells], *, extra: str | None = None) -> bytes:
        lines = [OLD + (f"{extra}," if extra else "")]
        for code, o, h, low, c, v in rows:
            cells = [code, "EQ", quote(o), h, low, c, c, o if "," not in o else "1", v]
            lines.append(
                ",".join(
                    [*cells, "1555720.00", f"{DAY:%d-%b-%Y}".upper(), "12", "INE000000001", ""]
                )
                + ("1," if extra else "")
            )
        return "\n".join(lines).encode("utf-8")


class TestUdiff(NseSuite):
    mapping = UDIFF

    def file(self, rows: Sequence[Cells], *, extra: str | None = None) -> bytes:
        names = NEW.split(",")
        lines = [NEW + (f",{extra}" if extra else "")]
        for code, o, h, low, c, v in rows:
            known = {
                "TradDt": DAY.isoformat(),
                "ISIN": "INE000000001",
                "TckrSymb": code,
                "SctySrs": "EQ",
                "OpnPric": quote(o),
                "HghPric": h,
                "LwPric": low,
                "ClsPric": c,
                "TtlTradgVol": v,
                "TtlTrfVal": "1555720.00",
            }
            line = ",".join(known.get(name, "") for name in names)
            lines.append(line + (",1" if extra else ""))
        return "\r\n".join(lines).encode("utf-8")


del ProviderSuite, NseSuite  # pytest collects the two concrete suites only


def test_the_dataset_cannot_be_registered() -> None:
    declared = syn.declaration(dataset_id="nse-eod", declared=declared_fields())
    with pytest.raises(DataValidationError, match="'open' cannot enter bar_daily: unspecified"):
        check_declaration(declared)
    assert "volume: adjustment basis" in gaps(declared)


def test_one_format_is_not_read_as_the_other() -> None:
    old = TestLegacy().file(GOOD)
    with pytest.raises(ProviderError):
        NseEodAdapter(UDIFF).decode(old)
    with pytest.raises(ProviderError, match="not an NSE format"):
        NseEodAdapter(replace(UDIFF, mapping_id="other/1"))
