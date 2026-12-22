"""NSE end-of-day equity files, both formats. **Blocked by merge gate NG-1** (P2-I08).

No official document states the adjustment basis of open, close and volume, so every field
of :func:`declared_fields` is ``unspecified`` and the dataset cannot be registered. The
column names come from extracts of NSE's format readme and from secondary sources; see
``docs/phase2/assessments/NSE-EOD.md``.

A security is identified by symbol **and** series, written ``SYMBOL/SERIES``: one symbol can
trade in several series on one day.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from qeq.core.errors import ProviderError
from qeq.data.model.dataset import (
    BAR_FIELDS,
    AdjustmentBasis,
    Delisted,
    FieldDeclaration,
    FieldOrigin,
    ProviderCapabilities,
    SessionScope,
)
from qeq.data.model.rows import DecodedBatch, FileFormat, FileMapping, MappedColumn
from qeq.data.providers.base import FetchRequest, FetchStep
from qeq.data.providers.file_bars import decode_records
from qeq.data.providers.tables import Records, read_csv, unzip

__all__ = ["LEGACY", "UDIFF", "NseEodAdapter", "declared_fields"]

#: The column that the adapter adds: symbol and series.
CODE: Final = "SYMBOL/SERIES"


def _mapping(
    mapping_id: str, targets: dict[str, str], ignored: tuple[str, ...], date_format: str
) -> FileMapping:
    return FileMapping(
        mapping_id=mapping_id,
        format=FileFormat.CSV,
        columns=tuple(MappedColumn(s, t, Decimal(1)) for s, t in targets.items()),
        ignored=ignored,
        venue="XNSE",
        currency="INR",
        date_format=date_format,
        encoding="utf-8",
        delimiter=",",
    )


#: Files until 5 July 2024 (``cmDDMMMYYYYbhav.csv``). The header ends with a comma.
LEGACY: Final = _mapping(
    "nse-legacy/1",
    {
        CODE: "code",
        "OPEN": "open",
        "HIGH": "high",
        "LOW": "low",
        "CLOSE": "close",
        "TOTTRDQTY": "volume",
        "TOTTRDVAL": "turnover",
        "TIMESTAMP": "session_date",
        "ISIN": "isin",
    },
    ("SYMBOL", "SERIES", "LAST", "PREVCLOSE", "TOTALTRADES", ""),
    "%d-%b-%Y",
)
_IGNORED: Final = (
    "BizDt Sgmt Src FinInstrmTp FinInstrmId TckrSymb SctySrs XpryDt FininstrmActlXpryDt "
    "StrkPric OptnTp FinInstrmNm LastPric PrvsClsgPric UndrlygPric SttlmPric OpnIntrst "
    "ChngInOpnIntrst TtlNbOfTxsExctd SsnId NewBrdLotQty Rmks Rsvd1 Rsvd2 Rsvd3 Rsvd4"
)
#: The common format since then (``BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv``).
UDIFF: Final = _mapping(
    "nse-udiff/1",
    {
        CODE: "code",
        "TradDt": "session_date",
        "ISIN": "isin",
        "OpnPric": "open",
        "HghPric": "high",
        "LwPric": "low",
        "ClsPric": "close",
        "TtlTradgVol": "volume",
        "TtlTrfVal": "turnover",
    },
    tuple(_IGNORED.split()),
    "%Y-%m-%d",
)
_IDENTITY: Final = {
    LEGACY.mapping_id: ("SYMBOL", "SERIES"),
    UDIFF.mapping_id: ("TckrSymb", "SctySrs"),
}


def declared_fields() -> tuple[FieldDeclaration, ...]:
    """What official documents support today: nothing that would let a field in."""
    return tuple(
        FieldDeclaration(
            name=name,
            basis=AdjustmentBasis.UNSPECIFIED,
            unit="shares" if name == "volume" else "currency",
            scale=Decimal(1),
            session_scope=SessionScope.UNSPECIFIED,
            price_source=None,
            origin=FieldOrigin.UNSPECIFIED,
            source=None,
        )
        for name in (*BAR_FIELDS, "turnover")
    )


class NseEodAdapter:
    """Decodes one of the two formats. The format is chosen by the caller, not guessed."""

    def __init__(self, mapping: FileMapping) -> None:
        if mapping.mapping_id not in _IDENTITY:
            raise ProviderError("not an NSE format", details={"reason": "unknown_format"})
        self.mapping = mapping

    @property
    def mapping_id(self) -> str:
        return self.mapping.mapping_id

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="nse",
            version=1,
            venues=("XNSE",),
            history_from=None,
            delisted=Delisted.UNSPECIFIED,
            corporate_actions=False,
            licence_notes="Not assessed",
            limits="Files brought by the owner",
        )

    def plan(self, request: FetchRequest) -> Sequence[FetchStep]:
        return ()

    def decode(self, content: bytes) -> DecodedBatch:
        found = read_csv(unzip(content), encoding="utf-8", delimiter=",")
        names = _IDENTITY[self.mapping_id]
        if not set(names) <= set(found.header):
            raise ProviderError(f"the file has no columns {names}", details={"reason": "columns"})
        symbol, series = (found.header.index(name) for name in names)

        def identified(cells: tuple[str | None, ...]) -> tuple[str | None, ...]:
            if len(cells) != len(found.header):
                return cells  # reported by its length
            parts = [(cells[i] or "").strip() for i in (symbol, series)]
            return (*cells, "/".join(parts) if all(parts) else "")

        records = Records((*found.header, CODE), tuple(identified(c) for c in found.cells))
        return decode_records(records, self.mapping)
