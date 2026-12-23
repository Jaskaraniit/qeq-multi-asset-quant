"""An adjusted panel is not a raw one, and there is no default method (P2-I13; AC-P2-15)."""

from qeq.data.corporate_actions.adjust import ADJ_SPLIT, AdjustedPanel, adjust
from qeq.data.pit.panel import BarPanel
from qeq.data.ports import PitReader


def takes_raw(panel: BarPanel) -> None: ...


def misuse(raw: BarPanel, adjusted: AdjustedPanel, reader: PitReader) -> None:
    takes_raw(adjusted)  # expect[arg-type]
    adjust(adjusted, {}, method=ADJ_SPLIT)  # expect[arg-type]
    adjust(raw, {})  # expect[call-arg]
    reader.adjusted(raw)  # expect[call-arg]
    reader.adjusted(raw, method="adj_split")  # expect[arg-type]
