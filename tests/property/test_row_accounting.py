"""For any file: accepted plus rejected equals input, and no value changes (AC-P2-08)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import examined
import synthetic_datasets as syn
import synthetic_market as market
from hypothesis import given, settings
from hypothesis import strategies as st

from qeq.data.model.bar_table import VALUES

STORE = examined.memory(declaration=syn.declaration(rejection_threshold=Decimal("0.99")))
numbers = st.one_of(
    st.decimals(-5, 500, places=2, allow_nan=False).map(str),
    st.sampled_from(["", "0", "x", "1e5", "0.0000000001", "99999999999999999999999999999"]),
)
rows = st.fixed_dictionaries(
    {
        "code": st.sampled_from(["ALPHA", "BETA", "GAMMA", "NOBODY", ""]),
        "session_date": st.integers(0, 380).map(
            lambda n: (date(2023, 12, 25) + timedelta(days=n)).isoformat()
        ),
        "venue": st.sampled_from(["XNSE", "XNYS"]),
        "currency": st.sampled_from(["INR", "USD"]),
        **dict.fromkeys(VALUES, numbers),
        "isin": st.just(""),
    }
)


@settings(deadline=None, max_examples=150)
@given(
    st.lists(
        st.one_of(
            rows,
            st.builds(
                market.row,
                st.sampled_from(market.COMPANIES),
                st.integers(0, 300).map(lambda n: date(2024, 1, 1) + timedelta(days=n)),
                st.decimals(2, 500, places=2, allow_nan=False).map(str),
            ),
        ),
        max_size=15,
    )
)
def test_every_record_has_one_outcome(file: list[dict[str, str]]) -> None:
    found = examined.check(STORE, file)
    accepted, rejected = found.accepted, found.rejections
    assert sorted([c.record for c in accepted] + [r.record for r in rejected]) == list(
        range(1, len(file) + 1)
    )
    assert found.report.records == found.report.accepted + found.report.rejected == len(file)
    for candidate in accepted:
        source = file[candidate.record - 1]
        for name in VALUES:
            text = source[name]
            assert candidate.values[name] == (Decimal(text) if text else None)
